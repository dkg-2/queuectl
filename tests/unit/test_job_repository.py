"""Unit tests for JobRepository."""

import threading
import pytest

from queuectl.db.job_repository import JobRepository


class TestCreateJob:
    """Tests for job creation."""

    def test_create_and_retrieve_job(self, job_repo, sample_job):
        """A created job should be retrievable by ID."""
        created = job_repo.create_job(sample_job)

        assert created["id"] == sample_job["id"]
        assert created["command"] == sample_job["command"]
        assert created["state"] == "pending"
        assert created["attempts"] == 0
        assert created["max_retries"] == sample_job["max_retries"]
        assert created["created_at"] is not None
        assert created["updated_at"] is not None

    def test_create_job_default_max_retries(self, job_repo):
        """Jobs without max_retries should default to 3."""
        job = {"id": "default-retry", "command": "echo test"}
        created = job_repo.create_job(job)
        assert created["max_retries"] == 3

    def test_create_duplicate_id_raises(self, job_repo, sample_job):
        """Creating a job with a duplicate ID should raise ValueError."""
        job_repo.create_job(sample_job)
        with pytest.raises(ValueError, match="already exists"):
            job_repo.create_job(sample_job)


class TestAcquireJob:
    """Tests for atomic job acquisition."""

    def test_acquire_returns_oldest_pending(self, job_repo, sample_jobs):
        """acquire_job should return the oldest pending job (FIFO)."""
        for job in sample_jobs:
            job_repo.create_job(job)

        acquired = job_repo.acquire_job("worker-1")
        assert acquired is not None
        assert acquired["id"] == "job-0"
        assert acquired["state"] == "processing"
        assert acquired["locked_by"] == "worker-1"

    def test_acquire_no_duplicates(self, job_repo, sample_job):
        """Two workers should not acquire the same job."""
        job_repo.create_job(sample_job)

        first = job_repo.acquire_job("worker-1")
        second = job_repo.acquire_job("worker-2")

        assert first is not None
        assert second is None  # No more pending jobs

    def test_acquire_concurrent_no_duplicates(self, job_repo):
        """Concurrent workers must not process the same job."""
        # Create a single job
        job_repo.create_job({"id": "concurrent-job", "command": "echo test"})

        results = []
        errors = []

        def acquire(worker_id):
            try:
                result = job_repo.acquire_job(worker_id)
                results.append((worker_id, result))
            except Exception as e:
                errors.append((worker_id, e))

        # Simulate 5 concurrent workers
        threads = [
            threading.Thread(target=acquire, args=(f"worker-{i}",))
            for i in range(5)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        assert not errors, f"Errors occurred: {errors}"

        # Exactly one worker should have acquired the job
        acquired = [r for r in results if r[1] is not None]
        assert len(acquired) == 1, f"Expected 1 acquisition, got {len(acquired)}"

    def test_acquire_returns_none_when_empty(self, job_repo):
        """acquire_job should return None when no pending jobs exist."""
        result = job_repo.acquire_job("worker-1")
        assert result is None


class TestStateTransitions:
    """Tests for job state changes."""

    def test_pending_to_completed(self, job_repo, sample_job):
        """Job should transition from pending to processing to completed."""
        job_repo.create_job(sample_job)
        acquired = job_repo.acquire_job("worker-1")
        assert acquired["state"] == "processing"

        job_repo.update_state(sample_job["id"], "completed")
        job = job_repo.get_by_id(sample_job["id"])
        assert job["state"] == "completed"

    def test_increment_attempts(self, job_repo, sample_job):
        """Incrementing attempts should return the new count."""
        job_repo.create_job(sample_job)

        count1 = job_repo.increment_attempts(sample_job["id"])
        assert count1 == 1

        count2 = job_repo.increment_attempts(sample_job["id"])
        assert count2 == 2

    def test_failed_with_error_message(self, job_repo, sample_job):
        """Failed jobs should store the error message."""
        job_repo.create_job(sample_job)
        job_repo.update_state(sample_job["id"], "failed", "Command not found")

        job = job_repo.get_by_id(sample_job["id"])
        assert job["state"] == "failed"
        assert job["error_message"] == "Command not found"


class TestDLQ:
    """Tests for Dead Letter Queue operations."""

    def test_move_to_dlq(self, job_repo, sample_job):
        """Moving a job to DLQ should set state to 'dead'."""
        job_repo.create_job(sample_job)
        job_repo.move_to_dlq(sample_job["id"])

        job = job_repo.get_by_id(sample_job["id"])
        assert job["state"] == "dead"
        assert job["locked_by"] is None

    def test_retry_from_dlq(self, job_repo, sample_job):
        """Retrying a DLQ job should reset to pending with 0 attempts."""
        job_repo.create_job(sample_job)
        job_repo.increment_attempts(sample_job["id"])
        job_repo.increment_attempts(sample_job["id"])
        job_repo.move_to_dlq(sample_job["id"])

        job_repo.retry_from_dlq(sample_job["id"])

        job = job_repo.get_by_id(sample_job["id"])
        assert job["state"] == "pending"
        assert job["attempts"] == 0
        assert job["error_message"] is None

    def test_retry_non_dead_job_raises(self, job_repo, sample_job):
        """Retrying a job that's not in DLQ should raise ValueError."""
        job_repo.create_job(sample_job)
        with pytest.raises(ValueError, match="not in DLQ"):
            job_repo.retry_from_dlq(sample_job["id"])

    def test_retry_nonexistent_job_raises(self, job_repo):
        """Retrying a non-existent job should raise ValueError."""
        with pytest.raises(ValueError, match="not found"):
            job_repo.retry_from_dlq("nonexistent")

    def test_get_dlq_jobs(self, job_repo, sample_jobs):
        """get_dlq_jobs should return only dead jobs."""
        for job in sample_jobs:
            job_repo.create_job(job)

        job_repo.move_to_dlq("job-0")
        job_repo.move_to_dlq("job-2")

        dlq = job_repo.get_dlq_jobs()
        assert len(dlq) == 2
        assert {j["id"] for j in dlq} == {"job-0", "job-2"}


class TestQueries:
    """Tests for query operations."""

    def test_get_by_state(self, job_repo, sample_jobs):
        """get_by_state should filter correctly."""
        for job in sample_jobs:
            job_repo.create_job(job)

        job_repo.update_state("job-0", "completed")
        job_repo.update_state("job-1", "completed")

        pending = job_repo.get_by_state("pending")
        completed = job_repo.get_by_state("completed")

        assert len(pending) == 3
        assert len(completed) == 2

    def test_get_counts_by_state(self, job_repo, sample_jobs):
        """get_counts_by_state should return all state counts."""
        for job in sample_jobs:
            job_repo.create_job(job)

        job_repo.update_state("job-0", "completed")
        job_repo.move_to_dlq("job-1")

        counts = job_repo.get_counts_by_state()
        assert counts["pending"] == 3
        assert counts["completed"] == 1
        assert counts["dead"] == 1
        assert counts["processing"] == 0
        assert counts["failed"] == 0

    def test_get_nonexistent_job(self, job_repo):
        """Getting a non-existent job should return None."""
        assert job_repo.get_by_id("nonexistent") is None
