"""Integration tests for QueueCTL workflow scenarios.

These tests validate the expected test scenarios from the assignment:
1. Basic job completes successfully
2. Failed job retries with backoff and moves to DLQ
3. Multiple workers process jobs without overlap
4. Invalid commands fail gracefully
5. Job data survives restart
"""

import threading
import time
import pytest

from queuectl.db.job_repository import JobRepository
from queuectl.db.config_repository import ConfigRepository
from queuectl.services.retry_service import RetryService
from queuectl.services.job_executor import JobExecutor


class TestBasicJobCompletion:
    """Scenario 1: Basic job completes successfully."""

    def test_echo_command_completes(self, job_repo):
        """A simple echo command should complete successfully."""
        job = {"id": "echo-test", "command": "echo hello", "max_retries": 3}
        job_repo.create_job(job)

        # Simulate worker: acquire and execute
        acquired = job_repo.acquire_job("worker-1")
        assert acquired is not None
        assert acquired["state"] == "processing"

        executor = JobExecutor()
        success, stdout, stderr = executor.execute(acquired["command"])

        assert success is True
        assert "hello" in stdout

        job_repo.update_state(acquired["id"], "completed")
        final = job_repo.get_by_id("echo-test")
        assert final["state"] == "completed"


class TestRetryAndDLQ:
    """Scenario 2: Failed job retries with backoff and moves to DLQ."""

    def test_failed_job_exhausts_retries_to_dlq(self, job_repo, config_repo):
        """A failing command should retry N times then move to DLQ."""
        max_retries = 3
        job = {"id": "fail-test", "command": "exit 1", "max_retries": max_retries}
        job_repo.create_job(job)

        executor = JobExecutor()
        retry_service = RetryService()
        backoff_base = config_repo.get_float("backoff-base")

        for attempt in range(1, max_retries + 1):
            # Acquire job
            if attempt == 1:
                acquired = job_repo.acquire_job("worker-1")
            else:
                # Simulate backoff expiry — manually set next_retry_at to past
                job_repo.set_next_retry_at("fail-test", "2000-01-01T00:00:00Z")
                job_repo.update_state("fail-test", "failed")
                acquired = job_repo.acquire_retryable_job("worker-1")

            assert acquired is not None, f"Failed to acquire on attempt {attempt}"

            # Execute (will fail)
            success, stdout, stderr = executor.execute(acquired["command"])
            assert success is False

            # Handle failure
            new_attempts = job_repo.increment_attempts(acquired["id"])
            assert new_attempts == attempt

            if retry_service.should_move_to_dlq(new_attempts, max_retries):
                job_repo.move_to_dlq(acquired["id"])
            else:
                delay = retry_service.calculate_delay(new_attempts, backoff_base)
                assert delay == backoff_base ** new_attempts
                job_repo.update_state(acquired["id"], "failed", stderr)

        # Verify final state
        final = job_repo.get_by_id("fail-test")
        assert final["state"] == "dead"
        assert final["attempts"] == max_retries

    def test_backoff_delays_increase(self, config_repo):
        """Backoff delays should increase exponentially."""
        retry = RetryService()
        base = config_repo.get_float("backoff-base")

        delays = [retry.calculate_delay(i, base) for i in range(1, 5)]
        # Each delay should be greater than the previous
        for i in range(1, len(delays)):
            assert delays[i] > delays[i - 1]


class TestMultiWorkerNoOverlap:
    """Scenario 3: Multiple workers process jobs without overlap."""

    def test_no_duplicate_processing(self, job_repo):
        """10 jobs with 3 concurrent workers should each be processed exactly once."""
        # Create 10 jobs
        for i in range(10):
            job_repo.create_job(
                {"id": f"parallel-{i}", "command": f"echo {i}", "max_retries": 3}
            )

        acquired_jobs = []
        lock = threading.Lock()

        def worker_loop(worker_id):
            """Simulate a worker acquiring jobs."""
            while True:
                job = job_repo.acquire_job(worker_id)
                if job is None:
                    break
                with lock:
                    acquired_jobs.append((worker_id, job["id"]))
                # Simulate processing
                job_repo.update_state(job["id"], "completed")

        # Run 3 workers concurrently
        threads = [
            threading.Thread(target=worker_loop, args=(f"worker-{i}",))
            for i in range(3)
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=10)

        # Verify: all 10 jobs acquired, no duplicates
        job_ids = [jid for _, jid in acquired_jobs]
        assert len(job_ids) == 10
        assert len(set(job_ids)) == 10  # All unique

        # Verify all completed
        for i in range(10):
            job = job_repo.get_by_id(f"parallel-{i}")
            assert job["state"] == "completed"


class TestInvalidCommands:
    """Scenario 4: Invalid commands fail gracefully."""

    def test_nonexistent_command(self, job_repo):
        """A nonexistent command should fail without crashing."""
        job = {
            "id": "invalid-cmd",
            "command": "totally_nonexistent_command_xyz_123",
            "max_retries": 1,
        }
        job_repo.create_job(job)

        acquired = job_repo.acquire_job("worker-1")
        executor = JobExecutor()
        success, stdout, stderr = executor.execute(acquired["command"])

        assert success is False
        assert stderr  # Should have an error message

    def test_empty_command_handling(self):
        """Executor should handle empty commands gracefully."""
        executor = JobExecutor()
        success, stdout, stderr = executor.execute("")
        # May succeed (empty command is valid in some shells) or fail
        # The important thing is it doesn't crash
        assert isinstance(success, bool)


class TestPersistence:
    """Scenario 5: Job data survives restart."""

    def test_jobs_persist_across_repo_instances(self, job_repo):
        """Jobs should persist when creating a new repository instance."""
        # Create jobs with first instance
        job_repo.create_job({"id": "persist-1", "command": "echo persist", "max_retries": 3})
        job_repo.create_job({"id": "persist-2", "command": "echo persist2", "max_retries": 3})

        # Create a new instance (simulating restart)
        new_repo = JobRepository()

        # Verify data persists
        job1 = new_repo.get_by_id("persist-1")
        job2 = new_repo.get_by_id("persist-2")

        assert job1 is not None
        assert job1["command"] == "echo persist"
        assert job2 is not None
        assert job2["command"] == "echo persist2"

    def test_state_persists(self, job_repo):
        """Job state changes should persist across instances."""
        job_repo.create_job({"id": "state-persist", "command": "echo test", "max_retries": 3})
        job_repo.update_state("state-persist", "completed")

        new_repo = JobRepository()
        job = new_repo.get_by_id("state-persist")
        assert job["state"] == "completed"
