"""End-to-end CLI tests for QueueCTL.

Tests the CLI interface by executing commands via subprocess,
validating output and exit codes.
"""

import json
import os
import subprocess
import sys
import tempfile

import pytest

from queuectl.db import database


@pytest.fixture(autouse=True)
def cli_env(tmp_path):
    """Set up a temporary DB for CLI tests via environment variable."""
    db_path = str(tmp_path / "cli_test.db")
    env = os.environ.copy()
    env["QUEUECTL_DB_PATH"] = db_path
    # Initialize the DB
    database.set_db_path(db_path)
    database.init_db()
    yield env
    database.set_db_path(None)


def run_cli(args: list[str], env: dict) -> subprocess.CompletedProcess:
    """Run a queuectl CLI command and return the result."""
    cmd = [sys.executable, "-m", "queuectl.cli"] + args
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        errors="replace",
        env=env,
        timeout=10,
    )


class TestEnqueueCLI:
    """E2E tests for the enqueue command."""

    def test_enqueue_valid_job(self, cli_env):
        """Enqueuing a valid job should succeed."""
        job = json.dumps({"id": "e2e-1", "command": "echo hello"})
        result = run_cli(["enqueue", job], cli_env)
        assert result.returncode == 0
        assert "e2e-1" in result.stdout

    def test_enqueue_auto_id(self, cli_env):
        """Enqueuing without an ID should auto-generate one."""
        job = json.dumps({"command": "echo auto"})
        result = run_cli(["enqueue", job], cli_env)
        assert result.returncode == 0
        assert "Job enqueued" in result.stdout

    def test_enqueue_duplicate_id(self, cli_env):
        """Enqueuing with a duplicate ID should fail."""
        job = json.dumps({"id": "dup-1", "command": "echo test"})
        run_cli(["enqueue", job], cli_env)
        result = run_cli(["enqueue", job], cli_env)
        assert result.returncode != 0
        assert "already exists" in result.stderr

    def test_enqueue_invalid_json(self, cli_env):
        """Invalid JSON should produce a clear error."""
        result = run_cli(["enqueue", "not-json"], cli_env)
        assert result.returncode != 0
        assert "Invalid JSON" in result.stderr

    def test_enqueue_missing_command(self, cli_env):
        """Missing 'command' field should produce a clear error."""
        job = json.dumps({"id": "no-cmd"})
        result = run_cli(["enqueue", job], cli_env)
        assert result.returncode != 0
        assert "command" in result.stderr.lower()


class TestStatusCLI:
    """E2E tests for the status command."""

    def test_status_empty_queue(self, cli_env):
        """Status should work on an empty queue."""
        result = run_cli(["status"], cli_env)
        assert result.returncode == 0
        assert "Job Queue Status" in result.stdout
        assert "Active Workers: 0" in result.stdout

    def test_status_with_jobs(self, cli_env):
        """Status should show correct counts after enqueuing."""
        for i in range(3):
            job = json.dumps({"id": f"status-{i}", "command": f"echo {i}"})
            run_cli(["enqueue", job], cli_env)

        result = run_cli(["status"], cli_env)
        assert result.returncode == 0
        assert "3" in result.stdout  # Should show 3 pending


class TestListCLI:
    """E2E tests for the list command."""

    def test_list_pending(self, cli_env):
        """List should show pending jobs."""
        job = json.dumps({"id": "list-1", "command": "echo test"})
        run_cli(["enqueue", job], cli_env)

        result = run_cli(["list", "--state", "pending"], cli_env)
        assert result.returncode == 0
        assert "list-1" in result.stdout

    def test_list_invalid_state(self, cli_env):
        """Invalid state should show an error."""
        result = run_cli(["list", "--state", "invalid"], cli_env)
        assert result.returncode != 0

    def test_list_empty(self, cli_env):
        """List should handle empty results."""
        result = run_cli(["list", "--state", "completed"], cli_env)
        assert result.returncode == 0
        assert "No jobs found" in result.stdout


class TestConfigCLI:
    """E2E tests for the config command."""

    def test_config_set_and_get(self, cli_env):
        """Setting then getting a config value should work."""
        run_cli(["config", "set", "max-retries", "7"], cli_env)
        result = run_cli(["config", "get", "max-retries"], cli_env)
        assert result.returncode == 0
        assert "7" in result.stdout

    def test_config_invalid_key(self, cli_env):
        """Invalid config key should produce an error."""
        result = run_cli(["config", "get", "nonexistent"], cli_env)
        assert result.returncode != 0

    def test_config_invalid_value(self, cli_env):
        """Invalid config value should produce an error."""
        result = run_cli(["config", "set", "max-retries", "abc"], cli_env)
        assert result.returncode != 0


class TestDLQCLI:
    """E2E tests for the DLQ command."""

    def test_dlq_list_empty(self, cli_env):
        """DLQ list should work when empty."""
        result = run_cli(["dlq", "list"], cli_env)
        assert result.returncode == 0
        assert "No jobs in the DLQ" in result.stdout

    def test_dlq_retry_nonexistent(self, cli_env):
        """Retrying a nonexistent job should fail."""
        result = run_cli(["dlq", "retry", "nonexistent"], cli_env)
        assert result.returncode != 0
        assert "not found" in result.stderr


class TestHelpTexts:
    """E2E tests for help text output."""

    def test_main_help(self, cli_env):
        """Main help should list all commands."""
        result = run_cli(["--help"], cli_env)
        assert result.returncode == 0
        for cmd in ["enqueue", "worker", "status", "list", "dlq", "config"]:
            assert cmd in result.stdout

    def test_enqueue_help(self, cli_env):
        """Enqueue help should show usage."""
        result = run_cli(["enqueue", "--help"], cli_env)
        assert result.returncode == 0
        assert "JOB_JSON" in result.stdout

    def test_worker_help(self, cli_env):
        """Worker help should show subcommands."""
        result = run_cli(["worker", "--help"], cli_env)
        assert result.returncode == 0
        assert "start" in result.stdout
        assert "stop" in result.stdout

    def test_version(self, cli_env):
        """Version flag should show version."""
        result = run_cli(["--version"], cli_env)
        assert result.returncode == 0
        assert "1.0.0" in result.stdout
