"""LangGraph checkpoints in the application database, one row per run.

A run's graph state (messages, steps and what each step returned) is saved after every node. If
the API process driving a run dies, another process loads the latest checkpoint and continues from
the node that was interrupted instead of starting over. Only the latest checkpoint is kept: runs
never travel back in time, they only resume.
"""
import base64
import json
import threading
from datetime import datetime

from langgraph.checkpoint.base import BaseCheckpointSaver, CheckpointTuple, get_checkpoint_id, get_checkpoint_metadata

from database import connection
from database.models import AgentCheckpoint, AgentRun


class StaleOwner(Exception):
    """The process writing this checkpoint no longer holds the run's lease."""


def _pack(typed):
    kind, data = typed
    return [kind, base64.b64encode(data).decode('ascii')]


def _unpack(packed):
    return packed[0], base64.b64decode(packed[1])


class DatabaseCheckpointer(BaseCheckpointSaver):
    """Keeps the latest checkpoint of each thread (a run id) in ``agent_checkpoints``.

    LangGraph calls put and put_writes from different threads, and both read, change and save the
    same row, so they are serialised: without the lock a late put_writes can save an older state
    over a newer checkpoint and channel values go missing. Only the lease holder writes a run, so a
    process-wide lock is enough.
    """
    _lock = threading.RLock()

    def _load(self, db, thread_id):
        row = db.get(AgentCheckpoint, thread_id)
        return (json.loads(row.data), row) if row else (None, None)

    def _check_owner(self, db, config):
        owner = config['configurable'].get('lease_owner')
        if owner:
            run = db.get(AgentRun, config['configurable']['thread_id'])
            if run is not None and run.owner != owner:
                raise StaleOwner(config['configurable']['thread_id'])

    def _save(self, db, thread_id, state, row):
        data = json.dumps(state, separators=(',', ':'))
        if row:
            row.data, row.updated_at = data, datetime.utcnow()
        else:
            db.add(AgentCheckpoint(run_id=thread_id, data=data))
        db.commit()

    def get_tuple(self, config):
        thread_id = config['configurable']['thread_id']
        with self._lock, connection.SessionLocal() as db:
            state, _ = self._load(db, thread_id)
        if not state:
            return None
        wanted = get_checkpoint_id(config)
        if wanted and wanted != state['id']:
            return None
        checkpoint = self.serde.loads_typed(_unpack(state['checkpoint']))
        values = {}
        for channel, version in checkpoint['channel_versions'].items():
            blob = state['blobs'].get(channel)
            if blob and blob['version'] == str(version) and blob['value'][0] != 'empty':
                values[channel] = self.serde.loads_typed(_unpack(blob['value']))
        ns = config['configurable'].get('checkpoint_ns', '')
        return CheckpointTuple(
            config={'configurable': {'thread_id': thread_id, 'checkpoint_ns': ns, 'checkpoint_id': state['id']}},
            checkpoint={**checkpoint, 'channel_values': values},
            metadata=self.serde.loads_typed(_unpack(state['metadata'])),
            pending_writes=[(task, channel, self.serde.loads_typed(_unpack(value))) for task, channel, value in state.get('writes', [])],
            parent_config=({'configurable': {'thread_id': thread_id, 'checkpoint_ns': ns, 'checkpoint_id': state['parent']}}
                           if state.get('parent') else None),
        )

    def list(self, config, *, filter=None, before=None, limit=None):
        found = self.get_tuple(config) if config else None
        if found:
            yield found

    def put(self, config, checkpoint, metadata, new_versions):
        thread_id = config['configurable']['thread_id']
        ns = config['configurable'].get('checkpoint_ns', '')
        copy = checkpoint.copy()
        values = copy.pop('channel_values')
        with self._lock, connection.SessionLocal() as db:
            self._check_owner(db, config)
            state, row = self._load(db, thread_id)
            blobs = (state or {}).get('blobs', {})
            for channel, version in new_versions.items():
                typed = self.serde.dumps_typed(values[channel]) if channel in values else ('empty', b'')
                blobs[channel] = {'version': str(version), 'value': _pack(typed)}
            self._save(db, thread_id, {
                'id': checkpoint['id'], 'parent': config['configurable'].get('checkpoint_id'),
                'checkpoint': _pack(self.serde.dumps_typed(copy)),
                'metadata': _pack(self.serde.dumps_typed(get_checkpoint_metadata(config, metadata))),
                'blobs': blobs, 'writes': [],
            }, row)
        return {'configurable': {'thread_id': thread_id, 'checkpoint_ns': ns, 'checkpoint_id': checkpoint['id']}}

    def put_writes(self, config, writes, task_id, task_path=''):
        thread_id = config['configurable']['thread_id']
        with self._lock, connection.SessionLocal() as db:
            self._check_owner(db, config)
            state, row = self._load(db, thread_id)
            if not state or state['id'] != config['configurable'].get('checkpoint_id'):
                return
            seen = {(task, channel) for task, channel, _ in state['writes']}
            for channel, value in writes:
                if (task_id, channel) not in seen:
                    state['writes'].append([task_id, channel, _pack(self.serde.dumps_typed(value))])
            self._save(db, thread_id, state, row)

    def delete_thread(self, thread_id):
        with self._lock, connection.SessionLocal() as db:
            db.query(AgentCheckpoint).filter_by(run_id=thread_id).delete()
            db.commit()
