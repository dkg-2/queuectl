"""Shared pytest fixtures for QueueCTL tests."""

import os
import tempfile
import pytest

from queuectl.db import database
from queuectl.db.job_repository import JobRepository
from queuectl.db.config_repository import ConfigRepository
from queuectl.db.worker_repository import WorkerRepository


@pytest.fixture(autouse=True)
def tmp_db(tmp_path):
    """Create a temporary SQLite database for each test.

    This fixture is autouse, so every test automatically gets
    an isolated database.
    """
    db_path = str(tmp_path / "test_queuectl.db")
    database.set_db_path(db_path)
    database.init_db()
    yield db_path
    # Reset the override after test
    database.set_db_path(None)


@pytest.fixture
def job_repo():
    """Provide a JobRepository instance."""
    return JobRepository()


@pytest.fixture
def config_repo():
    """Provide a ConfigRepository instance."""
    return ConfigRepository()


@pytest.fixture
def worker_repo():
    """Provide a WorkerRepository instance."""
    return WorkerRepository()


@pytest.fixture
def sample_job():
    """Provide a sample job dict for testing."""
    return {
        "id": "test-job-1",
        "command": "echo hello",
        "max_retries": 3,
    }


@pytest.fixture
def sample_jobs():
    """Provide multiple sample job dicts."""
    return [
        {"id": f"job-{i}", "command": f"echo job {i}", "max_retries": 3}
        for i in range(5)
    ]
