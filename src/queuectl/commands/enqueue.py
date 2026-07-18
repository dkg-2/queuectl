"""Enqueue command — add a new job to the queue."""

import json
import uuid

import click

from queuectl.db.job_repository import JobRepository
from queuectl.db.config_repository import ConfigRepository
from queuectl.utils.formatters import print_success, print_error


@click.command()
@click.argument("job_json")
def enqueue(job_json: str):
    """Add a new job to the queue.

    JOB_JSON is a JSON string with the job specification.

    \b
    Required fields:
      command  — The shell command to execute

    \b
    Optional fields:
      id          — Unique job ID (auto-generated if omitted)
      max_retries — Max retry attempts (default from config)

    \b
    Examples:
      queuectl enqueue '{"command":"echo hello"}'
      queuectl enqueue '{"id":"job1","command":"sleep 5"}'
      queuectl enqueue '{"id":"job2","command":"echo done","max_retries":5}'
    """
    # Parse the JSON input
    try:
        job_data = json.loads(job_json)
    except json.JSONDecodeError as e:
        print_error(f"Invalid JSON: {e}")
        raise SystemExit(1)

    # Validate required fields
    if not isinstance(job_data, dict):
        print_error("Job specification must be a JSON object")
        raise SystemExit(1)

    if "command" not in job_data or not job_data["command"].strip():
        print_error("Missing required field: 'command'")
        raise SystemExit(1)

    # Auto-generate ID if not provided
    if "id" not in job_data or not job_data["id"].strip():
        job_data["id"] = str(uuid.uuid4())[:8]

    # Apply default max_retries from config if not specified
    if "max_retries" not in job_data:
        config_repo = ConfigRepository()
        job_data["max_retries"] = config_repo.get_int("max-retries")
    else:
        # Validate max_retries type
        try:
            job_data["max_retries"] = int(job_data["max_retries"])
            if job_data["max_retries"] < 0:
                raise ValueError()
        except (ValueError, TypeError):
            print_error("'max_retries' must be a non-negative integer")
            raise SystemExit(1)

    # Insert the job
    job_repo = JobRepository()
    try:
        created_job = job_repo.create_job(job_data)
        print_success(f"Job enqueued: {created_job['id']}")
        click.echo(f"     Command:     {created_job['command']}")
        click.echo(f"     Max Retries: {created_job['max_retries']}")
    except ValueError as e:
        print_error(str(e))
        raise SystemExit(1)
