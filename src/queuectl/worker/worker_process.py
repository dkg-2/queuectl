"""Worker process — standalone process that polls for and executes jobs.

This module is spawned as a separate Python process by the WorkerManager.
It continuously polls the database for pending/retryable jobs, executes them,
and handles retries with exponential backoff.

Usage:
    python -m queuectl.worker.worker_process --worker-id <id>
"""

import argparse
import sys
import time
from datetime import datetime, timezone, timedelta

# Ensure the parent package is importable when run as a script
import os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from queuectl.db.database import init_db
from queuectl.db.job_repository import JobRepository
from queuectl.db.config_repository import ConfigRepository
from queuectl.db.worker_repository import WorkerRepository
from queuectl.services.job_executor import JobExecutor
from queuectl.services.retry_service import RetryService
from queuectl.utils.logger import get_logger


def worker_loop(worker_id: str) -> None:
    """Main worker loop — poll for jobs and execute them.

    Args:
        worker_id: Unique identifier for this worker process.
    """
    logger = get_logger(worker_id)
    logger.info(f"Worker {worker_id} started (PID: {os.getpid()})")

    # Initialize components
    init_db()
    job_repo = JobRepository()
    config_repo = ConfigRepository()
    worker_repo = WorkerRepository()
    executor = JobExecutor()
    retry_service = RetryService()

    # Register this worker
    worker_repo.register(worker_id, os.getpid())

    try:
        while True:
            # ── 1. Check if we've been asked to stop ──
            if _should_stop(worker_id, worker_repo):
                logger.info(f"Worker {worker_id} received stop signal, shutting down gracefully")
                break

            # ── 2. Try to acquire a pending job (atomic) ──
            job = job_repo.acquire_job(worker_id)

            # ── 3. If no pending job, check for retryable failed jobs ──
            if not job:
                job = job_repo.acquire_retryable_job(worker_id)

            # ── 4. If still no job, sleep and poll again ──
            if not job:
                poll_interval = config_repo.get_int("poll-interval") / 1000.0
                time.sleep(poll_interval)
                continue

            # ── 5. Execute the job ──
            logger.info(f"Executing job {job['id']}: {job['command']}")

            success, stdout, stderr = executor.execute(job["command"])

            if success:
                # ── Success! ──
                job_repo.update_state(job["id"], "completed")
                job_repo.release_lock(job["id"])
                logger.info(f"Job {job['id']} completed successfully")
                if stdout:
                    logger.debug(f"Job {job['id']} output: {stdout[:500]}")
            else:
                # ── Failed — retry or DLQ ──
                _handle_failure(
                    job, stderr, job_repo, config_repo,
                    retry_service, logger
                )

    except KeyboardInterrupt:
        logger.info(f"Worker {worker_id} interrupted, shutting down")
    except Exception as e:
        logger.error(f"Worker {worker_id} crashed: {e}")
        raise
    finally:
        # Mark worker as stopped and clean up
        try:
            worker_repo.set_status(worker_id, "stopped")
            logger.info(f"Worker {worker_id} stopped")
        except Exception:
            pass


def _handle_failure(
    job: dict,
    error_message: str,
    job_repo: JobRepository,
    config_repo: ConfigRepository,
    retry_service: RetryService,
    logger,
) -> None:
    """Handle a failed job — retry with backoff or move to DLQ.

    Args:
        job: The failed job dict.
        error_message: Error description from execution.
        job_repo: Job repository instance.
        config_repo: Config repository instance.
        retry_service: Retry service instance.
        logger: Logger instance.
    """
    new_attempts = job_repo.increment_attempts(job["id"])
    max_retries = job["max_retries"]

    if retry_service.should_move_to_dlq(new_attempts, max_retries):
        # Exhausted all retries → Dead Letter Queue
        job_repo.update_state(job["id"], "dead", error_message)
        job_repo.release_lock(job["id"])
        logger.warning(
            f"Job {job['id']} moved to DLQ after {new_attempts}/{max_retries} attempts: {error_message}"
        )
    else:
        # Schedule retry with exponential backoff
        backoff_base = config_repo.get_float("backoff-base")
        delay = retry_service.calculate_delay(new_attempts, backoff_base)
        next_retry = datetime.now(timezone.utc) + timedelta(seconds=delay)
        next_retry_str = next_retry.strftime("%Y-%m-%dT%H:%M:%SZ")

        job_repo.update_state(job["id"], "failed", error_message)
        job_repo.set_next_retry_at(job["id"], next_retry_str)
        job_repo.release_lock(job["id"])

        logger.info(
            f"Job {job['id']} failed (attempt {new_attempts}/{max_retries}), "
            f"retry in {delay:.1f}s: {error_message}"
        )


def _should_stop(worker_id: str, worker_repo: WorkerRepository) -> bool:
    """Check if this worker has been asked to stop.

    Workers check their status in the database each poll cycle.
    The 'worker stop' command sets status to 'stopping'.

    Args:
        worker_id: This worker's ID.
        worker_repo: Worker repository instance.

    Returns:
        True if the worker should stop.
    """
    try:
        worker = worker_repo.get_by_id(worker_id)
        if worker is None:
            return True  # Record deleted — stop
        return worker["status"] == "stopping"
    except Exception:
        return False  # On error, keep running


def main():
    """Entry point when run as a script."""
    parser = argparse.ArgumentParser(description="QueueCTL Worker Process")
    parser.add_argument(
        "--worker-id",
        required=True,
        help="Unique identifier for this worker",
    )
    args = parser.parse_args()

    worker_loop(args.worker_id)


if __name__ == "__main__":
    main()
