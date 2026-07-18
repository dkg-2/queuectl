"""Worker process tracking data access layer for QueueCTL."""

import os
import signal
import sys
from datetime import datetime, timezone

from queuectl.db.database import get_connection


class WorkerRepository:
    """Handles worker process registration and status tracking."""

    def register(self, worker_id: str, pid: int) -> None:
        """Register a new worker process.

        Args:
            worker_id: Unique identifier for the worker.
            pid: OS process ID of the worker.
        """
        now = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        conn = get_connection()
        try:
            conn.execute(
                """INSERT INTO workers (id, pid, started_at, status)
                   VALUES (?, ?, ?, 'running')
                   ON CONFLICT(id) DO UPDATE SET
                       pid = excluded.pid,
                       started_at = excluded.started_at,
                       status = 'running'""",
                (worker_id, pid, now),
            )
            conn.commit()
        finally:
            conn.close()

    def get_by_id(self, worker_id: str) -> dict | None:
        """Get a worker by ID.

        Args:
            worker_id: The worker ID.

        Returns:
            Worker dict or None.
        """
        conn = get_connection()
        try:
            row = conn.execute(
                "SELECT * FROM workers WHERE id = ?", (worker_id,)
            ).fetchone()
            return dict(row) if row else None
        finally:
            conn.close()

    def set_status(self, worker_id: str, status: str) -> None:
        """Update the status of a specific worker.

        Args:
            worker_id: The worker ID.
            status: New status ('running', 'stopping', 'stopped').
        """
        conn = get_connection()
        try:
            conn.execute(
                "UPDATE workers SET status = ? WHERE id = ?",
                (status, worker_id),
            )
            conn.commit()
        finally:
            conn.close()

    def set_all_stopping(self) -> int:
        """Set all running workers to 'stopping' status.

        Returns:
            Number of workers affected.
        """
        conn = get_connection()
        try:
            cursor = conn.execute(
                "UPDATE workers SET status = 'stopping' WHERE status = 'running'"
            )
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()

    def get_running(self) -> list[dict]:
        """Get all workers with 'running' status.

        Returns:
            List of worker dicts.
        """
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT * FROM workers WHERE status = 'running' ORDER BY started_at ASC"
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def get_all_active(self) -> list[dict]:
        """Get all workers that are running or stopping.

        Returns:
            List of worker dicts.
        """
        conn = get_connection()
        try:
            rows = conn.execute(
                "SELECT * FROM workers WHERE status IN ('running', 'stopping') ORDER BY started_at ASC"
            ).fetchall()
            return [dict(row) for row in rows]
        finally:
            conn.close()

    def remove(self, worker_id: str) -> None:
        """Remove a worker record from the database.

        Args:
            worker_id: The worker ID to remove.
        """
        conn = get_connection()
        try:
            conn.execute("DELETE FROM workers WHERE id = ?", (worker_id,))
            conn.commit()
        finally:
            conn.close()

    def remove_stopped(self) -> int:
        """Remove all stopped worker records.

        Returns:
            Number of records removed.
        """
        conn = get_connection()
        try:
            cursor = conn.execute(
                "DELETE FROM workers WHERE status = 'stopped'"
            )
            conn.commit()
            return cursor.rowcount
        finally:
            conn.close()

    def cleanup_dead(self) -> int:
        """Remove workers whose PIDs no longer exist in the OS.

        Returns:
            Number of stale records cleaned up.
        """
        workers = self.get_all_active()
        cleaned = 0

        for worker in workers:
            if not self._is_process_alive(worker["pid"]):
                self.remove(worker["id"])
                cleaned += 1

        return cleaned

    @staticmethod
    def _is_process_alive(pid: int) -> bool:
        """Check if a process with the given PID is still alive.

        Args:
            pid: Process ID to check.

        Returns:
            True if the process is alive, False otherwise.
        """
        if sys.platform == "win32":
            # Windows: use tasklist to check
            try:
                import subprocess

                result = subprocess.run(
                    ["tasklist", "/FI", f"PID eq {pid}", "/NH"],
                    capture_output=True,
                    text=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
                return str(pid) in result.stdout
            except Exception:
                return False
        else:
            # Unix: send signal 0 to check if process exists
            try:
                os.kill(pid, 0)
                return True
            except (OSError, ProcessLookupError):
                return False
