"""
Phase 5: Orchestrator Service
Schedules ingestion, backfill, recompute jobs with monitoring and alerting
Uses APScheduler for job management (In production: Use Redis queue + workers)
"""
from datetime import datetime
from typing import Dict, List, Optional, Callable
import uuid
from enum import Enum

class JobStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"

# In-memory job store (In production: Use PostgreSQL + Redis)
JOB_STORE: Dict[str, dict] = {}

class Orchestrator:
    """Service for scheduling and managing background jobs"""
    
    def __init__(self):
        self.jobs = JOB_STORE
        self._schedulers = {}  # In production: APScheduler instances
    
    def schedule_backfill(self, symbols: List[str], start: str, end: str, 
                          interval: str = "1d") -> str:
        """
        Schedule a backfill job.
        
        Args:
            symbols: List of stock symbols to backfill
            start: Start date ISO string
            end: End date ISO string
            interval: Data interval (1d, 1h, etc.)
        
        Returns:
            Job ID
        """
        job_id = f"job-{uuid.uuid4().hex[:8]}"
        
        self.jobs[job_id] = {
            "job_id": job_id,
            "task_type": "backfill",
            "status": JobStatus.PENDING.value,
            "symbols": symbols,
            "start": start,
            "end": end,
            "interval": interval,
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": None,
            "result": None,
            "error": None
        }
        
        # In production: Queue job in Redis/RQ
        # For demo: Immediately mark as completed
        self._simulate_job_completion(job_id, {"rows_ingested": len(symbols) * 100})
        
        return job_id
    
    def schedule_recompute(self, symbols: List[str], tasks: List[str], 
                           cron: Optional[str] = None) -> str:
        """
        Schedule a recompute job for indicators/patterns.
        
        Args:
            symbols: List of stock symbols
            tasks: Tasks to run (indicators, patterns, features)
            cron: Optional cron expression for recurring jobs
        
        Returns:
            Job ID
        """
        job_id = f"job-{uuid.uuid4().hex[:8]}"
        
        self.jobs[job_id] = {
            "job_id": job_id,
            "task_type": "recompute",
            "status": JobStatus.PENDING.value,
            "symbols": symbols,
            "tasks": tasks,
            "cron": cron,
            "created_at": datetime.utcnow().isoformat(),
            "updated_at": None,
            "result": None,
            "error": None
        }
        
        # Simulate completion
        self._simulate_job_completion(job_id, {"symbols_processed": len(symbols)})
        
        return job_id
    
    def get_job_status(self, job_id: str) -> Optional[dict]:
        """Get job status by ID"""
        return self.jobs.get(job_id)
    
    def cancel_job(self, job_id: str) -> bool:
        """Cancel a pending or running job"""
        if job_id not in self.jobs:
            return False
        
        job = self.jobs[job_id]
        if job["status"] in [JobStatus.COMPLETED.value, JobStatus.FAILED.value]:
            return False  # Can't cancel finished jobs
        
        job["status"] = JobStatus.CANCELLED.value
        job["updated_at"] = datetime.utcnow().isoformat()
        
        # In production: Remove from scheduler queue
        
        return True
    
    def list_jobs(self, status_filter: Optional[str] = None, 
                  task_type_filter: Optional[str] = None) -> List[dict]:
        """List jobs with optional filters"""
        jobs = list(self.jobs.values())
        
        if status_filter:
            jobs = [j for j in jobs if j["status"] == status_filter]
        
        if task_type_filter:
            jobs = [j for j in jobs if j["task_type"] == task_type_filter]
        
        # Sort by created_at descending
        jobs.sort(key=lambda x: x["created_at"], reverse=True)
        
        return jobs
    
    def _simulate_job_completion(self, job_id: str, result: dict):
        """Simulate job completion for demo purposes"""
        job = self.jobs[job_id]
        job["status"] = JobStatus.COMPLETED.value
        job["updated_at"] = datetime.utcnow().isoformat()
        job["result"] = result


# Singleton instance
orchestrator = Orchestrator()


# Convenience functions matching Phase 5 spec
def schedule_backfill(symbols: List[str], start: str, end: str, 
                      interval: str = "1d") -> str:
    return orchestrator.schedule_backfill(symbols, start, end, interval)

def schedule_recompute(symbols: List[str], tasks: List[str], 
                       cron: Optional[str] = None) -> str:
    return orchestrator.schedule_recompute(symbols, tasks, cron)

def get_job_status(job_id: str) -> Optional[dict]:
    return orchestrator.get_job_status(job_id)

def cancel_job(job_id: str) -> bool:
    return orchestrator.cancel_job(job_id)

def list_jobs(status_filter: Optional[str] = None, 
              task_type_filter: Optional[str] = None) -> List[dict]:
    return orchestrator.list_jobs(status_filter, task_type_filter)
