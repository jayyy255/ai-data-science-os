import os
import sys
import time
from datetime import datetime, timedelta
from dotenv import load_dotenv
load_dotenv()

# Add root directory to sys.path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from database.connection import SessionLocal, engine
from database.schema import initialize_database
from database.models import TrainingJob, Project, TimelineEvent, KnowledgeCard, WorkerHeartbeat
from pipeline.kafka_worker import TrainingWorker
from services.jobs import JobHeartbeat, reap_stale_jobs

class JobTakenOver(Exception):
    """The job is no longer running under this worker."""


def main(once=False):
    """Poll the database queue. With once=True (Kubernetes ScaledJob pods), run at most one job and exit."""
    from services.config import validate_or_exit
    validate_or_exit()
    initialize_database(engine)
    print("Starting background training database worker...")
    db_session_maker = SessionLocal
    training_pipeline = TrainingWorker(db_session_maker=db_session_maker)
    
    # Running jobs whose worker died (crash, OOM, eviction, node loss) stop sending heartbeats; the
    # reaper requeues them (or fails them after repeated interruptions). The API runs it too, so jobs
    # are recovered even when no worker is running (KEDA scales from queued jobs only).
    try:
        reap_stale_jobs()
    except Exception as cleanup_err:
        print(f"Error reaping stale jobs: {cleanup_err}")

    while True:
        db = db_session_maker()
        try:
            db.merge(WorkerHeartbeat(id=1, timestamp=datetime.utcnow()))
            db.commit()
            # Query the next 'queued' job in the database
            job = db.query(TrainingJob).filter(TrainingJob.status == 'queued').order_by(TrainingJob.created_at.asc()).first()
            if job:
                job_id = job.id
                project_id = job.project_id
                imputation_method = job.imputation_method or "Median"
                requested_models = job.models_json
                
                print(f"Found queued job {job_id} for project {project_id}")
                claimed = db.query(TrainingJob).filter(TrainingJob.id == job_id, TrainingJob.status == 'queued').update({'status': 'running', 'started_at': datetime.utcnow(), 'heartbeat_at': datetime.utcnow()}, synchronize_session=False)
                db.commit()
                if not claimed:
                    db.close()
                    continue
                
                # Fetch project details
                project = db.query(Project).filter(Project.id == project_id).first()
                if not project:
                    print(f"Project {project_id} not found. Failing job.")
                    job.status = 'failed'
                    job.completed_at = datetime.utcnow()
                    db.commit()
                    db.close()
                    continue
                
                target = project.target_variable
                problem_type = project.problem_type
                
                # Update project status to Training
                project.status = "Training"
                db.commit()
                
                # Release DB session during heavy training process to prevent connection pool exhaustion
                db.close()
                
                # Run the actual models fitting and HPO search pipeline
                try:
                    with JobHeartbeat(job_id):
                        results = training_pipeline.process_training_job(
                            project_id=project_id,
                            target=target,
                            problem_type=problem_type,
                            imputation_method=imputation_method,
                            models=requested_models
                        )
                    
                    # Re-open session to save completed status
                    db_save = db_session_maker()
                    
                    # Update job record
                    job_to_update = db_save.query(TrainingJob).filter(TrainingJob.id == job_id).first()
                    if job_to_update.status != 'running':
                        raise JobTakenOver(job_to_update.status)
                    job_to_update.status = 'completed'
                    job_to_update.completed_at = datetime.utcnow()
                    job_to_update.artifact_path = results.get("model_path")
                    job_to_update.metrics_json = {
                        "best_model": results["best_model"],
                        "best_metric": results["best_f1"] if results["best_f1"] is not None else results["best_mse"],
                        "trials_run": results["trials_run"],
                        "hpo_trials": results["hpo_trials"],
                        "execution_log": results["execution_log"],
                        "model_selection": results["model_selection"],
                        "model_family": results.get("model_family"),
                        "imputation": results.get("imputation"),
                        "environment": results.get("environment"),
                        "sandbox": results["sandbox"]
                    }
                    
                    # Update project status
                    p = db_save.query(Project).filter(Project.id == project_id).first()
                    p.status = "Ready for Deployment"
                    
                    # Update Knowledge Card
                    card = db_save.query(KnowledgeCard).filter(KnowledgeCard.project_id == project_id).first()
                    if card:
                        card.best_model = results["best_model"]
                        card.best_f1 = results.get("best_f1")
                        card.best_accuracy = results.get("best_accuracy")
                        card.models_tested_count = results["trials_run"]
                        card.top_features = results["top_features"]
                        card.shap_global_json = results["shap_global"]
                        card.shap_local_json = results['shap_local']
                        card.best_mse = results.get('best_mse')
                        card.model_path = results.get("model_path")
                        card.status = "Ready for Deployment"
                        
                    # Save timeline logs
                    db_save.add(TimelineEvent(
                        project_id=project_id,
                        title="Model Training Completed",
                        description=results["model_selection"]["reason"],
                        event_type="success"
                    ))
                    db_save.add(TimelineEvent(
                        project_id=project_id,
                        title="Knowledge Card Updated",
                        description="Level 1, 2, and 3 knowledge summaries updated with final model performance outputs.",
                        event_type="info"
                    ))
                    
                    db_save.commit()
                    db_save.close()
                    print(f"Job {job_id} completed successfully.")
                    
                except JobTakenOver as taken:
                    # The reaper requeued or failed the job while this worker looked dead; its result is discarded.
                    print(f"Job {job_id} is {taken} now; discarding this worker's result.")
                    db_save.close()
                except Exception as train_err:
                    print(f"Training execution failed for job {job_id}: {train_err}")
                    db_fail = db_session_maker()
                    j = db_fail.query(TrainingJob).filter(TrainingJob.id == job_id).first()
                    if j.status != 'running':
                        print(f"Job {job_id} is {j.status} now; not recording this worker's failure.")
                        db_fail.close()
                        j = None
                    if j is not None:
                        from services.sandbox import redact
                        j.metrics_json = {**(j.metrics_json or {}), 'error': redact(str(train_err))[:1000]}
                        j.status = 'failed'
                        j.completed_at = datetime.utcnow()
                    
                        p = db_fail.query(Project).filter(Project.id == project_id).first()
                        p.status = "Failed"
                        failed_card = db_fail.query(KnowledgeCard).filter_by(project_id=project_id).first()
                        if failed_card:
                            failed_card.status = 'Failed'
                    
                        db_fail.add(TimelineEvent(
                            project_id=project_id,
                            title="Model Training Failed",
                            description=f"Execution error: {redact(str(train_err))[:500]}",
                            event_type="error"
                        ))
                        db_fail.commit()
                        db_fail.close()
            else:
                db.close()
        except Exception as db_err:
            print(f"Worker database query loop error: {db_err}")
            db.close()
        
        if once:
            # One pod per queued job: exit after one claimed job, or at once if another pod got it.
            break
        # Sleep briefly to avoid high CPU usage
        time.sleep(3)

if __name__ == "__main__":
    main(once='--once' in sys.argv[1:] or os.getenv('AIDSO_WORKER_ONCE') == '1')
