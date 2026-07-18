"""Job data access layer for QueueCTL."""

from datetime import datetime, timezone

from queuectl.db.database import get_connection


class JobRepository:
    """Handles all job-related database operations."""

    def create_job(self, job: dict) -> dict:
        """Insert a new job into the database.

        Args:
            job: Dictionary with at least 'id' and 'command' fields.

        Returns:
            The created job as a dictionary.

        Raises:
            ValueError: If a job with the same ID already exists.
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = get_connection()
        try:
            # Check for duplicate ID
            existing = conn.execute(
                "SELECT id FROM jobs WHERE id = ?", (job["id"],)
            ).fetchone()
            if existing:
                raise ValueError(f"Job with ID '{job['id']}' already exists")

            conn.execute(
                """INSERT INTO jobs (id, command, state, attempts, max_retries, created_at, updated_at)
                   VALUES (?, ?, 'pending', 0, ?, ?, ?)""",
                (
                    job["id"],
                    job["command"],
                    job.get("max_retries", 3),
                    now,
                    now,
                ),
            )
            conn.commit()
            return self.get_by_id(job["id"])
        finally:
            conn.close()

    def acquire_job(self, worker_id: str) -> dict | None:
        """Atomically claim the next pending job for a worker.

        Uses BEGIN IMMEDIATE to get an exclusive write lock,
        preventing race conditions between multiple workers.

        Args:
            worker_id: The ID of the worker claiming the job.

        Returns:
            The acquired job dict, or None if no jobs are available.
        """
        conn = get_connection()
        try:
            conn.execute("BEGIN IMMEDIATE")

            row = conn.execute(
                """SELECT id FROM jobs
                   WHERE state = 'pending'
                   ORDER BY created_at ASC
                   LIMIT 1"""
            ).fetchone()

            if not row:
                conn.execute("COMMIT")
                return None

            job_id = row["id"]
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

            conn.execute(
                """UPDATE jobs
                   SET state = 'processing',
                       locked_by = ?,
                       locked_at = ?,
                       updated_at = ?
                   WHERE id = ?""",
                (worker_id, now, now, job_id),
            )
            conn.execute("COMMIT")

            return self.get_by_id(job_id)
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def acquire_retryable_job(self, worker_id: str) -> dict | None:
        """Atomically claim the next retryable failed job whose backoff has expired.

        Args:
            worker_id: The ID of the worker claiming the job.

        Returns:
            The acquired job dict, or None if no retryable jobs are available.
        """
        conn = get_connection()
        try:
            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            conn.execute("BEGIN IMMEDIATE")

            row = conn.execute(
                """SELECT id FROM jobs
                   WHERE state = 'failed'
                     AND next_retry_at IS NOT NULL
                     AND next_retry_at <= ?
                   ORDER BY next_retry_at ASC
                   LIMIT 1""",
                (now,),
            ).fetchone()

            if not row:
                conn.execute("COMMIT")
                return None

            job_id = row["id"]

            conn.execute(
                """UPDATE jobs
                   SET state = 'processing',
                       locked_by = ?,
                       locked_at = ?,
                       updated_at = ?,
                       next_retry_at = NULL
                   WHERE id = ?""",
                (worker_id, now, now, job_id),
            )
            conn.execute("COMMIT")

            return self.get_by_id(job_id)
        except Exception:
            conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    def update_state(
        self, job_id: str, state: str, error_message: str | None = None
    ) -> None:
        """Update the state of a job.

        Args:
            job_id: The job ID.
            state: New state value.
            error_message: Optional error message (for failed/dead states).
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = get_connection()
        try:
            conn.execute(
                """UPDATE jobs
                   SET state = ?,
                       error_message = ?,
                       updated_at = ?
                   WHERE id = ?""",
                (state, error_message, now, job_id),
            )
            conn.commit()
        finally:
            conn.close()

    def increment_attempts(self, job_id: str) -> int:
        """Increment the attempt counter for a job.

        Args:
            job_id: The job ID.

        Returns:
            The new attempt count.
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = get_connection()
        try:
            conn.execute(
                """UPDATE jobs
                   SET attempts = attempts + 1,
                       updated_at = ?
                   WHERE id = ?""",
                (now, job_id),
            )
            conn.commit()

            row = conn.execute(
                "SELECT attempts FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
            return row["attempts"] if row else 0
        finally:
            conn.close()

    def get_by_id(self, job_id: str) -> dict | None:
        """Fetch a single job by ID.

        Args:
            job_id: The job ID.

        Returns:
            Job dict or None if not found.
        """
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def get_by_state(self, state: str) -> list[dict]:
        """Fetch all jobs with a given state.

        Args:
            state: Job state to filter by.

        Returns:
            List of job dicts.
        """
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT * FROM jobs WHERE state = ? ORDER BY created_at ASC",
                (state,),
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def get_counts_by_state(self) -> dict:
        """Get aggregate counts of jobs per state.

        Returns:
            Dict mapping state names to counts.
        """
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT state, COUNT(*) as count FROM jobs GROUP BY state"
            ).fetchall()
            counts = {row["state"]: row["count"] for row in rows}

            # Ensure all states are present
            for state in ("pending", "processing", "completed", "failed", "dead"):
                counts.setdefault(state, 0)

            return counts
        finally:
            conn.close()

    def move_to_dlq(self, job_id: str) -> None:
        """Move a job to the Dead Letter Queue.

        Args:
            job_id: The job ID to move to DLQ.
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = get_connection()
        try:
            conn.execute(
                """UPDATE jobs
                   SET state = 'dead',
                       locked_by = NULL,
                       locked_at = NULL,
                       next_retry_at = NULL,
                       updated_at = ?
                   WHERE id = ?""",
                (now, job_id),
            )
            conn.commit()
        finally:
            conn.close()

    def retry_from_dlq(self, job_id: str) -> None:
        """Move a job from DLQ back to pending state.

        Args:
            job_id: The job ID to retry.

        Raises:
            ValueError: If the job is not in 'dead' state.
        """
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT state FROM jobs WHERE id = ?", (job_id,)
            ).fetchone()

            if not row:
                raise ValueError(f"Job '{job_id}' not found")
            if row["state"] != "dead":
                raise ValueError(
                    f"Job '{job_id}' is not in DLQ (current state: {row['state']})"
                )

            now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            conn.execute(
                """UPDATE jobs
                   SET state = 'pending',
                       attempts = 0,
                       error_message = NULL,
                       locked_by = NULL,
                       locked_at = NULL,
                       next_retry_at = NULL,
                       updated_at = ?
                   WHERE id = ?""",
                (now, job_id),
            )
            conn.commit()
        finally:
            conn.close()

    def get_dlq_jobs(self) -> list[dict]:
        """Get all jobs in the Dead Letter Queue.

        Returns:
            List of job dicts with state 'dead'.
        """
        return self.get_by_state("dead")

    def set_next_retry_at(self, job_id: str, timestamp: str) -> None:
        """Schedule the next retry time for a failed job.

        Args:
            job_id: The job ID.
            timestamp: ISO format timestamp for when to retry.
        """
        conn = get_connection()
        try:
            conn.execute(
                """UPDATE jobs
                   SET next_retry_at = ?,
                       updated_at = ?
                   WHERE id = ?""",
                (timestamp, timestamp, job_id),
            )
            conn.commit()
        finally:
            conn.close()

    def release_lock(self, job_id: str) -> None:
        """Release the lock on a job (clear locked_by and locked_at).

        Args:
            job_id: The job ID.
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = get_connection()
        try:
            conn.execute(
                """UPDATE jobs
                   SET locked_by = NULL,
                       locked_at = NULL,
                       updated_at = ?
                   WHERE id = ?""",
                (now, job_id),
            )
            conn.commit()
        finally:
            conn.close()
