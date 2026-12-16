"""Security contract tests, plus real Docker isolation/cleanup probes."""
import hashlib
import hmac
import json
import os
import subprocess
import time
import unittest
from unittest.mock import patch
from services.sandbox import (SandboxError, client_environment, docker_command, docker_environment, execution_command,
                              kubernetes_namespace, revoke_command, run_operation)


class SandboxProtocolTests(unittest.TestCase):
    def test_command_enforces_boundaries_and_inherits_no_app_secrets(self):
        command = docker_command('aidso-job-test', 120)
        for flag in ('--network=none', '--read-only', '--user=65532:65532', '--cap-drop=ALL',
                     '--security-opt=no-new-privileges:true', '--pids-limit=64', '--pull=never'):
            self.assertIn(flag, command)
        self.assertFalse(any('mount' in argument or 'volume' in argument for argument in command))
        with patch.dict(os.environ, {'DATABASE_URL': 'test-secret', 'AWS_SECRET_ACCESS_KEY': 'test-secret', 'GEMINI_API_KEY': 'test-secret'}):
            self.assertNotIn('DATABASE_URL', docker_environment())
            self.assertNotIn('AWS_SECRET_ACCESS_KEY', docker_environment())
            self.assertNotIn('GEMINI_API_KEY', docker_environment())

    def test_single_use_credentials_and_response_binding(self):
        credentials, job_ids = [], []
        def execute(command, raw, name, timeout):
            request = json.loads(raw)
            credentials.append(request['credential'])
            job_ids.append(request['body']['job_id'])
            response = {'job_id': job_ids[-1], 'request_digest': request['request_digest'], 'ok': True, 'network_blocked': True, 'result': {'valid': True}, 'artifacts': {}}
            response['signature'] = hmac.new(credentials[-1].encode(), json.dumps(response, sort_keys=True, separators=(',', ':')).encode(), hashlib.sha256).hexdigest()
            return json.dumps(response).encode(), credentials[-1].encode()
        with patch('services.sandbox._execute', side_effect=execute):
            for _ in range(2):
                result, _, audit = run_operation('validate_csv', files={'dataset.csv': b'x\n1'}, with_audit=True)
                self.assertTrue(result['valid'])
                self.assertNotIn(credentials[-1], json.dumps(audit))
                self.assertTrue(audit['credential_revoked'])
        self.assertEqual(len(set(credentials)), 2)
        self.assertEqual(len(set(job_ids)), 2)

    def test_invalid_output_and_unsupported_execution_fail_closed(self):
        with self.assertRaises(ValueError):
            run_operation('shell', {'command': 'whoami'})
        with self.assertRaises(ValueError):
            run_operation('predict', files={'../outside': b'data'})
        with patch('services.sandbox._execute', return_value=(b'{"signature":"forged"}', b'')):
            with self.assertRaises(SandboxError):
                run_operation('probe')

    def test_expired_and_cross_job_responses_are_rejected(self):
        def response_for(raw, change_job=False):
            request = json.loads(raw)
            response = {'job_id': 'different-job' if change_job else request['body']['job_id'],
                        'request_digest': request['request_digest'], 'ok': True, 'network_blocked': True, 'result': {}, 'artifacts': {}}
            response['signature'] = hmac.new(request['credential'].encode(), json.dumps(response, sort_keys=True, separators=(',', ':')).encode(), hashlib.sha256).hexdigest()
            return json.dumps(response).encode(), b''
        with patch('services.sandbox._execute', side_effect=lambda command, raw, name, timeout: response_for(raw, True)):
            with self.assertRaises(SandboxError):
                run_operation('probe')
        with patch('services.sandbox._execute', side_effect=lambda command, raw, name, timeout: response_for(raw)), patch('services.sandbox.time.time', side_effect=[100, 10000]):
            with self.assertRaises(SandboxError):
                run_operation('probe')
        with patch('services.sandbox.subprocess.Popen', side_effect=FileNotFoundError):
            with self.assertRaises(SandboxError):
                run_operation('probe')


class NetworkSelfCheckTests(unittest.TestCase):
    """The sandbox proves it has no network on every run; the broker refuses answers without that proof."""

    @staticmethod
    def signed(raw, **fields):
        request = json.loads(raw)
        response = {'job_id': request['body']['job_id'], 'request_digest': request['request_digest'], 'ok': True, 'result': {'valid': True}, 'artifacts': {}, **fields}
        response['signature'] = hmac.new(request['credential'].encode(), json.dumps(response, sort_keys=True, separators=(',', ':')).encode(), hashlib.sha256).hexdigest()
        return json.dumps(response).encode(), b''

    def test_answers_without_network_proof_are_refused(self):
        for fields in ({}, {'network_blocked': False}, {'network_blocked': 'yes'}):
            with patch('services.sandbox._execute', side_effect=lambda command, raw, name, timeout: self.signed(raw, **fields)):
                with self.assertRaises(SandboxError) as caught:
                    run_operation('validate_csv', files={'dataset.csv': b'x\n1'})
                self.assertIn('network', str(caught.exception))
        with patch('services.sandbox._execute', side_effect=lambda command, raw, name, timeout: self.signed(raw, network_blocked=True)):
            self.assertTrue(run_operation('validate_csv', files={'dataset.csv': b'x\n1'})['valid'])

    def test_a_refused_connection_counts_as_network(self):
        from sandbox import isolation
        def connect(address, timeout):
            if address[1] == 53:
                raise ConnectionRefusedError()
            raise TimeoutError()
        targets = [('10.96.0.1', 443), ('10.96.0.10', 53), ('1.1.1.1', 443)]
        with patch('sandbox.isolation._targets', return_value=targets), patch('sandbox.isolation.socket.create_connection', side_effect=connect):
            self.assertFalse(isolation.network_blocked())
        with patch('sandbox.isolation.socket.create_connection', side_effect=TimeoutError()):
            self.assertTrue(isolation.network_blocked())
        with patch('sandbox.isolation.socket.create_connection', side_effect=OSError(101, 'Network is unreachable')):
            self.assertTrue(isolation.network_blocked())

    @unittest.skipIf(os.name == 'nt', 'the sandbox entrypoint uses the Linux-only resource module')
    def test_entrypoint_refuses_to_run_with_network(self):
        import io
        from sandbox import entrypoint
        body = {'job_id': 'j1', 'operation': 'validate_csv', 'payload': {}, 'expires_at': time.time() + 60, 'files': {}}
        digest = hashlib.sha256(json.dumps(body, allow_nan=False, separators=(',', ':')).encode()).hexdigest()
        stdin = io.TextIOWrapper(io.BytesIO(json.dumps({'body': body, 'credential': 'c', 'request_digest': digest}).encode()))
        stdout = io.StringIO()
        with patch('sandbox.isolation.network_blocked', return_value=False), patch('sandbox.operations.execute') as execute, \
                patch.object(entrypoint.sys, 'stdin', stdin), patch.object(entrypoint.sys, 'stdout', stdout):
            entrypoint.main()
        response = json.loads(stdout.getvalue())
        execute.assert_not_called()
        self.assertFalse(response['ok'])
        self.assertFalse(response['network_blocked'])
        self.assertEqual(response['error_type'], 'IsolationError')


class KubernetesBackendTests(unittest.TestCase):
    ENV = {'AIDSO_SANDBOX_BACKEND': 'kubernetes', 'AIDSO_SANDBOX_NAMESPACE': 'aidso',
           'AIDSO_SANDBOX_IMAGE': 'registry.example/aidso-sandbox:1', 'AIDSO_SANDBOX_MEMORY_MB': '1024',
           'AIDSO_SANDBOX_CPUS': '0.5'}

    def test_pod_has_the_same_boundaries_as_the_container(self):
        with patch.dict(os.environ, self.ENV):
            command = execution_command('aidso-job-test', 120)
        self.assertEqual(command[:4], ['kubectl', '--namespace=aidso', 'run', 'aidso-job-test'])
        for flag in ('--restart=Never', '--attach', '--stdin', '--override-type=merge',
                     '--image=registry.example/aidso-sandbox:1',
                     '--labels=app.kubernetes.io/name=aidso,app.kubernetes.io/component=sandbox-job'):
            self.assertIn(flag, command)
        self.assertNotIn('--rm', command)  # its "pod deleted" notice would corrupt the response stream
        pod = json.loads(next(arg for arg in command if arg.startswith('--overrides='))[len('--overrides='):])
        spec = pod['spec']
        self.assertEqual(pod['metadata']['labels'], {'app.kubernetes.io/name': 'aidso', 'app.kubernetes.io/component': 'sandbox-job'})
        self.assertFalse(spec['automountServiceAccountToken'])
        self.assertFalse(spec['enableServiceLinks'])
        self.assertFalse(spec['hostNetwork'] or spec['hostPID'] or spec['hostIPC'])
        self.assertEqual(spec['restartPolicy'], 'Never')
        self.assertEqual(spec['activeDeadlineSeconds'], 120 + 90)
        self.assertEqual(spec['securityContext']['runAsUser'], 65532)
        self.assertTrue(spec['securityContext']['runAsNonRoot'])
        [container] = spec['containers']
        self.assertTrue(container['stdin'] and container['stdinOnce'])
        self.assertFalse(container['tty'])
        context = container['securityContext']
        self.assertTrue(context['readOnlyRootFilesystem'])
        self.assertFalse(context['allowPrivilegeEscalation'] or context['privileged'])
        self.assertEqual(context['capabilities'], {'drop': ['ALL']})
        self.assertEqual(container['resources']['limits'], container['resources']['requests'])
        self.assertEqual(container['resources']['limits']['memory'], '1024Mi')
        self.assertEqual(container['resources']['limits']['cpu'], '0.5')
        self.assertEqual({volume['name']: volume['emptyDir']['medium'] for volume in spec['volumes']}, {'work': 'Memory', 'tmp': 'Memory'})
        self.assertNotIn('hostPath', json.dumps(spec))
        self.assertNotIn('runtimeClassName', spec)
        names = {item['name'] for item in container['env']}
        for secret in ('DATABASE_URL', 'AWS_SECRET_ACCESS_KEY', 'GEMINI_API_KEY'):
            self.assertNotIn(secret, names)

    def test_kubectl_inherits_only_cluster_access(self):
        with patch.dict(os.environ, {**self.ENV, 'KUBERNETES_SERVICE_HOST': '10.0.0.1', 'KUBERNETES_SERVICE_PORT': '443',
                                     'DATABASE_URL': 'test-secret', 'AWS_SECRET_ACCESS_KEY': 'test-secret', 'GEMINI_API_KEY': 'test-secret'}):
            env = client_environment()
        self.assertEqual(env['KUBERNETES_SERVICE_HOST'], '10.0.0.1')
        for secret in ('DATABASE_URL', 'AWS_SECRET_ACCESS_KEY', 'GEMINI_API_KEY'):
            self.assertNotIn(secret, env)

    def test_revocation_runtime_class_and_invalid_settings(self):
        with patch.dict(os.environ, {**self.ENV, 'AIDSO_SANDBOX_RUNTIME_CLASS': 'gvisor'}):
            self.assertEqual(revoke_command('aidso-job-x')[:5], ['kubectl', '--namespace=aidso', 'delete', 'pod', 'aidso-job-x'])
            command = execution_command('aidso-job-x', 60)
            self.assertIn('"runtimeClassName":"gvisor"', command[-1])
        for override in ({'AIDSO_SANDBOX_NAMESPACE': 'Bad_Namespace'}, {'AIDSO_SANDBOX_IMAGE_PULL_POLICY': 'Sometimes'},
                         {'AIDSO_SANDBOX_POD_START_TIMEOUT': '1'}, {'AIDSO_SANDBOX_BACKEND': 'podman'}):
            with patch.dict(os.environ, {**self.ENV, **override}), self.assertRaises(SandboxError):
                execution_command('aidso-job-x', 60)

    def test_credential_window_covers_pod_scheduling(self):
        seen = {}
        def execute(command, raw, name, timeout):
            request = json.loads(raw)
            seen['expires_in'] = request['body']['expires_at'] - time.time()
            seen['command'] = command
            response = {'job_id': request['body']['job_id'], 'request_digest': request['request_digest'], 'ok': True, 'network_blocked': True, 'result': {}, 'artifacts': {}}
            response['signature'] = hmac.new(request['credential'].encode(), json.dumps(response, sort_keys=True, separators=(',', ':')).encode(), hashlib.sha256).hexdigest()
            return json.dumps(response).encode(), b''
        with patch.dict(os.environ, {**self.ENV, 'AIDSO_SANDBOX_TIMEOUT': '30'}), patch('services.sandbox._execute', side_effect=execute):
            _, _, audit = run_operation('probe', with_audit=True)
        self.assertEqual(audit['backend'], 'kubernetes')
        self.assertEqual(seen['command'][0], 'kubectl')
        self.assertGreater(seen['expires_in'], 30 + 80)


@unittest.skipUnless(os.getenv('AIDSO_TEST_KUBERNETES') == '1', 'Set AIDSO_TEST_KUBERNETES=1 (with kubectl pointed at a cluster that has deploy/k8s applied) to run real pod tests')
class KubernetesSandboxTests(unittest.TestCase):
    """Runs the same isolation probe as DockerSandboxTests, but in a pod on a real cluster."""
    def setUp(self):
        self.env = patch.dict(os.environ, {'AIDSO_SANDBOX_BACKEND': 'kubernetes',
                                           'AIDSO_SANDBOX_NAMESPACE': os.getenv('AIDSO_SANDBOX_NAMESPACE', 'aidso'),
                                           'AWS_SECRET_ACCESS_KEY': 'must-not-leak', 'DATABASE_URL': 'must-not-leak'})
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_pod_isolation_probe(self):
        result = run_operation('probe')
        self.assertEqual(result['uid'], 65532)
        self.assertTrue(result['network_blocked'])
        self.assertTrue(result['read_only_root'])
        self.assertNotIn('AWS_SECRET_ACCESS_KEY', result['environment_keys'])
        self.assertNotIn('DATABASE_URL', result['environment_keys'])
        # The kubelet always injects the API server's address (KUBERNETES_SERVICE_HOST); the pod has
        # no token to use it and no network to reach it.
        self.assertIn('NoNewPrivs:\t1', result['status'])
        self.assertIn('CapEff:\t0000000000000000', result['status'])

    def test_timeout_removes_the_pod(self):
        names = []
        original = execution_command
        def capture(name, timeout):
            names.append(name)
            return original(name, timeout)
        with patch('services.sandbox.execution_command', side_effect=capture), patch.dict(os.environ, {'AIDSO_SANDBOX_TIMEOUT': '1', 'AIDSO_SANDBOX_POD_START_TIMEOUT': '5'}):
            with self.assertRaisesRegex(SandboxError, 'time limit'):
                run_operation('probe', {'sleep_seconds': 10})  # the probe caps its sleep at 10 s
        deadline = time.time() + 30
        while time.time() < deadline:
            found = subprocess.run(['kubectl', f'--namespace={kubernetes_namespace()}', 'get', 'pod', names[0], '--ignore-not-found', '-o', 'name'],
                                   capture_output=True, text=True)
            if not found.stdout.strip():
                break
            time.sleep(1)
        self.assertEqual(found.stdout.strip(), '')


@unittest.skipUnless(os.getenv('AIDSO_TEST_DOCKER') == '1', 'Set AIDSO_TEST_DOCKER=1 to run real container security tests')
class DockerSandboxTests(unittest.TestCase):
    def test_network_filesystem_identity_and_temporary_environment(self):
        with patch.dict(os.environ, {'AWS_SECRET_ACCESS_KEY': 'must-not-leak', 'DATABASE_URL': 'must-not-leak', 'GEMINI_API_KEY': 'must-not-leak'}):
            first = run_operation('probe')
            second = run_operation('probe')
        for result in (first, second):
            self.assertEqual(result['uid'], 65532)
            self.assertTrue(result['network_blocked'])
            self.assertTrue(result['read_only_root'])
            self.assertFalse(result['prior_marker'])
            self.assertNotIn('AWS_SECRET_ACCESS_KEY', result['environment_keys'])
            self.assertNotIn('DATABASE_URL', result['environment_keys'])
            self.assertIn('NoNewPrivs:\t1', result['status'])
            self.assertIn('CapEff:\t0000000000000000', result['status'])
        self.assertNotEqual(first['working_directory'], second['working_directory'])

    def test_timeout_removes_the_container(self):
        names = []
        original = docker_command
        def capture(name, timeout):
            names.append(name)
            return original(name, timeout)
        with patch('services.sandbox.docker_command', side_effect=capture), patch.dict(os.environ, {'AIDSO_SANDBOX_TIMEOUT': '1'}):
            with self.assertRaisesRegex(SandboxError, 'time limit'):
                run_operation('probe', {'sleep_seconds': 5})
        inspection = subprocess.run(['docker', 'inspect', names[0]], capture_output=True, env=docker_environment())
        self.assertNotEqual(inspection.returncode, 0)
