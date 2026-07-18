"""Worker manager — spawn and stop worker subprocesses."""

import os
import subprocess
import sys
import time
import uuid

from queuectl.db.worker_repository import WorkerRepository
from queuectl.utils.logger import get_logger

logger = get_logger("worker-manager")


class WorkerManager:
    """Manages the lifecycle of worker subprocesses."""

    def __init__(self):
        self.worker_repo = WorkerRepository()

    def start_workers(self, count: int) -> list[dict]:
        """Spawn N worker subprocesses.

        Each worker runs as an independent Python process executing
        the worker_process module.

        Args:
            count: Number of workers to start.

        Returns:
            List of dicts with 'id' and 'pid' for each started worker.
        """
        # Clean up stale records first
        self.worker_repo.cleanup_dead()

        started = []
        worker_script = os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "worker",
            "worker_process.py",
        )

        for _ in range(count):
            worker_id = f"worker-{uuid.uuid4().hex[:8]}"

            # Spawn the worker as a detached subprocess
            cmd = [sys.executable, worker_script, "--worker-id", worker_id]

            kwargs = {
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "stdin": subprocess.DEVNULL,
            }

            if sys.platform == "win32":
                # On Windows, use CREATE_NEW_PROCESS_GROUP + DETACHED_PROCESS
                kwargs["creationflags"] = (
                    subprocess.CREATE_NEW_PROCESS_GROUP
                    | subprocess.DETACHED_PROCESS
                    | subprocess.CREATE_NO_WINDOW
                )
            else:
                # On Unix, start a new session so the worker survives parent exit
                kwargs["start_new_session"] = True

            process = subprocess.Popen(cmd, **kwargs)

            # Register in the database
            self.worker_repo.register(worker_id, process.pid)

            started.append({"id": worker_id, "pid": process.pid})
            logger.info(f"Started worker {worker_id} (PID: {process.pid})")

        return started

    def stop_workers(self, timeout: float = 30.0) -> int:
        """Gracefully stop all running workers.

        Sets workers to 'stopping' in the DB. Workers poll this flag
        and exit after finishing their current job.

        Args:
            timeout: Maximum seconds to wait for graceful shutdown.

        Returns:
            Number of workers stopped.
        """
        # Clean up stale records
        self.worker_repo.cleanup_dead()

        active_workers = self.worker_repo.get_all_active()
        if not active_workers:
            return 0

        # Signal workers to stop via DB flag
        count = self.worker_repo.set_all_stopping()
        logger.info(f"Signaled {count} worker(s) to stop")

        # Wait for workers to finish gracefully
        start_time = time.time()
        while time.time() - start_time < timeout:
            still_alive = []
            for w in active_workers:
                if WorkerRepository._is_process_alive(w["pid"]):
                    still_alive.append(w)
                else:
                    self.worker_repo.remove(w["id"])

            if not still_alive:
                break

            time.sleep(1)
            active_workers = still_alive

        # Force-kill any remaining workers
        for w in active_workers:
            if WorkerRepository._is_process_alive(w["pid"]):
                self._force_kill(w["pid"])
                self.worker_repo.remove(w["id"])
                logger.warning(f"Force-killed worker {w['id']} (PID: {w['pid']})")

        # Clean up any remaining stopped records
        self.worker_repo.remove_stopped()

        return count

    def get_active_workers(self) -> list[dict]:
        """Get list of currently active workers (verified by PID).

        Returns:
            List of worker dicts for alive workers.
        """
        self.worker_repo.cleanup_dead()
        return self.worker_repo.get_running()

    @staticmethod
    def _force_kill(pid: int) -> None:
        """Force-kill a process by PID.

        Args:
            pid: Process ID to kill.
        """
        try:
            if sys.platform == "win32":
                subprocess.run(
                    ["taskkill", "/F", "/PID", str(pid)],
                    capture_output=True,
                    creationflags=subprocess.CREATE_NO_WINDOW,
                )
            else:
                import signal
                os.kill(pid, signal.SIGKILL)
        except Exception:
            pass  # Process may already be dead
