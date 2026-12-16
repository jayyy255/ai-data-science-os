from sqlalchemy import Column, Integer, String, Float, Boolean, ForeignKey, DateTime, JSON, Text
from sqlalchemy.orm import declarative_base, relationship
from datetime import datetime

Base = declarative_base()

class Project(Base):
    __tablename__ = 'projects'

    id = Column(String, primary_key=True)  # lower-case slugified name
    name = Column(String, nullable=False)
    target_variable = Column(String, nullable=False)
    problem_type = Column(String, nullable=False)  # classification, regression
    description = Column(String, nullable=True)
    username = Column(String, ForeignKey('users.username', ondelete='CASCADE'), nullable=True)
    status = Column(String, default='Created')  # Created, EDA, Preprocessed, Training, Ready
    dataset_path = Column(String, nullable=True)
    eda_profile_json = Column(JSON, nullable=True)
    eda_analysis = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)

    # Relationships
    decisions = relationship("DecisionMemory", back_populates="project", cascade="all, delete-orphan")
    timeline_events = relationship("TimelineEvent", back_populates="project", cascade="all, delete-orphan")
    knowledge_card = relationship("KnowledgeCard", back_populates="project", uselist=False, cascade="all, delete-orphan")
    api_keys = relationship("ApiKey", back_populates="project", cascade="all, delete-orphan")


class DecisionMemory(Base):
    __tablename__ = 'decision_memory'

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, ForeignKey('projects.id'), nullable=False)
    feature_name = Column(String, nullable=False)
    decision = Column(String, nullable=False)
    reason = Column(String, nullable=False)
    confidence = Column(Float, nullable=False)
    override_active = Column(Boolean, default=False)
    user_choice = Column(String, nullable=True)
    comparison_metrics_json = Column(JSON, nullable=True)

    project = relationship("Project", back_populates="decisions")


class TimelineEvent(Base):
    __tablename__ = 'timeline_events'

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, ForeignKey('projects.id'), nullable=False)
    title = Column(String, nullable=False)
    description = Column(String, nullable=False)
    event_type = Column(String, default='info')  # info, success, warning, error
    timestamp = Column(DateTime, default=datetime.utcnow)

    project = relationship("Project", back_populates="timeline_events")


class KnowledgeCard(Base):
    __tablename__ = 'knowledge_cards'

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, ForeignKey('projects.id'), nullable=False, unique=True)
    best_model = Column(String, nullable=True)
    best_f1 = Column(Float, nullable=True)
    best_accuracy = Column(Float, nullable=True)
    best_mse = Column(Float, nullable=True)
    rows_count = Column(Integer, default=0)
    columns_count = Column(Integer, default=0)
    missing_values_pct = Column(Float, default=0.0)
    balancing_method = Column(String, nullable=True)
    models_tested_count = Column(Integer, default=0)
    top_features = Column(JSON, nullable=True)  # List of strings
    status = Column(String, nullable=False)
    numerical_count = Column(Integer, default=0)
    categorical_count = Column(Integer, default=0)
    quality_health_json = Column(JSON, nullable=True)
    shap_global_json = Column(JSON, nullable=True)
    shap_local_json = Column(JSON, nullable=True)
    model_path = Column(String, nullable=True)
    models_comparison_json = Column(JSON, nullable=True)

    project = relationship("Project", back_populates="knowledge_card")


class User(Base):
    __tablename__ = 'users'

    id = Column(Integer, primary_key=True, autoincrement=True)
    full_name = Column(String, nullable=False)
    username = Column(String, unique=True, nullable=False, index=True)
    email = Column(String, unique=True, nullable=False, index=True)
    password_hash = Column(String, nullable=False)

    sessions = relationship("UserSession", back_populates="user", cascade="all, delete-orphan")


class UserSession(Base):
    __tablename__ = 'user_sessions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String, ForeignKey('users.username', ondelete='CASCADE'), nullable=False, index=True)
    refresh_token = Column(String, unique=True, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)

    user = relationship("User", back_populates="sessions")


class TrainingJob(Base):
    __tablename__ = 'training_jobs'

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)
    status = Column(String, nullable=False, default='queued') # queued, running, completed, failed
    model_type = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)
    artifact_path = Column(String, nullable=True)
    metrics_json = Column(JSON, nullable=True)
    imputation_method = Column(String, nullable=False, default='Median')
    models_json = Column(JSON, nullable=True)  # subset of the task's model family; null = whole family
    heartbeat_at = Column(DateTime, nullable=True)   # refreshed by the worker while it trains this job
    attempts = Column(Integer, nullable=True)        # times a worker claimed it; a reaped job is retried up to a limit
    request_key = Column(String, nullable=True, index=True)  # idempotency key of the agent step that queued it

    project = relationship("Project")

class AgentRun(Base):
    """One autonomous agent run: a goal, the steps the agent took and its final report."""
    __tablename__ = 'agent_runs'

    id = Column(String, primary_key=True)
    project_id = Column(String, ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)
    username = Column(String, nullable=False)
    goal = Column(String, nullable=False)
    mode = Column(String, nullable=False, default='auto')          # auto | review
    status = Column(String, nullable=False, default='queued')      # queued, running, waiting_approval, completed, failed, cancelled
    planner = Column(String, nullable=True)                         # gemini | local
    steps_json = Column(JSON, nullable=True)
    pending_json = Column(JSON, nullable=True)                      # change awaiting the user's decision in review mode
    decision = Column(String, nullable=True)                        # approve | reject
    report = Column(String, nullable=True)
    error = Column(String, nullable=True)
    cancel_requested = Column(Boolean, default=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)
    owner = Column(String, nullable=True)            # the API process driving the run
    lease_until = Column(DateTime, nullable=True)    # renewed while it drives; once expired any API process may resume the run
    resumes = Column(Integer, nullable=True)         # how many times the run was picked up again after its process died


class ProjectCreation(Base):
    """A project being created in the background (validation in a sandbox pod, profiling, Gemini)."""
    __tablename__ = 'project_creations'

    id = Column(String, primary_key=True)
    username = Column(String, ForeignKey('users.username', ondelete='CASCADE'), nullable=False, index=True)
    upload_id = Column(String, nullable=False)
    options_json = Column(JSON, nullable=True)
    status = Column(String, nullable=False, default='queued')     # queued | running | completed | failed
    stage = Column(String, nullable=True)                          # validating | profiling | saving | agent
    error = Column(String, nullable=True)
    error_kind = Column(String, nullable=True)                     # input (fix the file) | system (try again)
    project_id = Column(String, nullable=True)
    agent_run_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AgentCheckpoint(Base):
    """The latest LangGraph checkpoint of a run, so another process can continue it where it stopped."""
    __tablename__ = 'agent_checkpoints'

    run_id = Column(String, ForeignKey('agent_runs.id', ondelete='CASCADE'), primary_key=True)
    data = Column(Text, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)


class AgentEffect(Base):
    """One tool call of a run and its outcome. A resumed run reuses finished calls instead of repeating them."""
    __tablename__ = 'agent_effects'

    key = Column(String, primary_key=True)           # <run id>:<tool call id>
    run_id = Column(String, ForeignKey('agent_runs.id', ondelete='CASCADE'), nullable=False, index=True)
    tool = Column(String, nullable=False)
    status = Column(String, nullable=False)          # started | done
    result_json = Column(JSON, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
    completed_at = Column(DateTime, nullable=True)


class ModelVersion(Base):
    """A registered, immutable copy of a trained model; survives later retraining."""
    __tablename__ = 'model_versions'

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)
    version = Column(Integer, nullable=False)
    model_name = Column(String, nullable=False)
    problem_type = Column(String, nullable=False)
    metric_name = Column(String, nullable=False)
    validation_metric = Column(Float, nullable=True)
    test_metric = Column(Float, nullable=True)
    artifact_path = Column(String, nullable=False)
    training_job_id = Column(Integer, nullable=True)
    details_json = Column(JSON, nullable=True)      # imputation, preprocessing plan, family, params
    registered_by = Column(String, nullable=False, default='user')   # user | agent
    note = Column(String, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)


class WorkerHeartbeat(Base):
    __tablename__ = 'worker_heartbeats'
    id = Column(Integer, primary_key=True)
    timestamp = Column(DateTime, nullable=False, default=datetime.utcnow)


class DatasetUpload(Base):
    __tablename__ = 'dataset_uploads'
    id = Column(String, primary_key=True)
    username = Column(String, ForeignKey('users.username'), nullable=False, index=True)
    path = Column(String, nullable=False, unique=True)
    filename = Column(String, nullable=False)
    status = Column(String, nullable=False, default='pending')
    expires_at = Column(DateTime, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    sha256 = Column(String, nullable=True)
    approved_path = Column(String, nullable=True)
    scan_engine = Column(String, nullable=True)
    validated_at = Column(DateTime, nullable=True)


class ApiKey(Base):
    __tablename__ = 'api_keys'

    id = Column(Integer, primary_key=True, autoincrement=True)
    project_id = Column(String, ForeignKey('projects.id', ondelete='CASCADE'), nullable=False, index=True)
    name = Column(String, nullable=False, default='Default')
    key_hash = Column(String, nullable=False, index=True)
    key_prefix = Column(String, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)
    expires_at = Column(DateTime, nullable=True)
    revoked = Column(Boolean, default=False)
    last_used_at = Column(DateTime, nullable=True)

    project = relationship("Project", back_populates="api_keys")

    @staticmethod
    def hash_key(raw_key: str) -> str:
        import hashlib
        return hashlib.sha256(raw_key.strip().encode('utf-8')).hexdigest()

