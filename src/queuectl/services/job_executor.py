"""Job executor — runs shell commands via subprocess."""

import subprocess
import sys


class JobExecutor:
    """Executes job commands as shell subprocesses."""

    def execute(self, command: str, timeout: float | None = None) -> tuple[bool, str, str]:
        """Execute a shell command and return the result.

        Args:
            command: The shell command to execute.
            timeout: Optional timeout in seconds.

        Returns:
            Tuple of (success: bool, stdout: str, stderr: str).
        """
        try:
            kwargs = {
                "shell": True,
                "capture_output": True,
                "text": True,
                "timeout": timeout,
            }

            # On Windows, suppress the new console window
            if sys.platform == "win32":
                kwargs["creationflags"] = subprocess.CREATE_NO_WINDOW

            result = subprocess.run(command, **kwargs)

            if result.returncode == 0:
                return True, result.stdout.strip(), ""
            else:
                error = result.stderr.strip() or f"Exit code: {result.returncode}"
                return False, result.stdout.strip(), error

        except subprocess.TimeoutExpired:
            return False, "", f"Command timed out after {timeout}s"
        except FileNotFoundError:
            return False, "", f"Command not found: {command}"
        except OSError as e:
            return False, "", f"OS error executing command: {e}"
        except Exception as e:
            return False, "", f"Unexpected error: {e}"
