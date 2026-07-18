"""DLQ command — Dead Letter Queue operations."""

import click

from queuectl.db.job_repository import JobRepository
from queuectl.utils.formatters import (
    format_table,
    truncate,
    print_success,
    print_error,
    ICON_SKULL,
)


@click.group()
def dlq():
    """Dead Letter Queue operations.

    View and manage jobs that have exhausted all retry attempts.
    """
    pass


@dlq.command("list")
def dlq_list():
    """View all jobs in the Dead Letter Queue.

    \b
    Example:
      queuectl dlq list
    """
    job_repo = JobRepository()
    jobs = job_repo.get_dlq_jobs()

    click.echo()
    click.echo(click.style(f"  {ICON_SKULL} Dead Letter Queue", bold=True))
    click.echo()

    if not jobs:
        click.echo("  No jobs in the DLQ")
        click.echo()
        return

    headers = ["ID", "Command", "Attempts", "Error", "Failed At"]
    rows = []
    for job in jobs:
        rows.append([
            str(job["id"]),
            truncate(str(job["command"]), 30),
            str(job["attempts"]),
            truncate(str(job.get("error_message", "")), 30),
            str(job["updated_at"]),
        ])

    click.echo(format_table(headers, rows))
    click.echo()
    click.echo(f"  Total: {len(jobs)} job(s) in DLQ")
    click.echo()
    click.echo(
        click.style(
            "  Tip: Use 'queuectl dlq retry <job_id>' to retry a job",
            fg="cyan",
        )
    )
    click.echo()


@dlq.command("retry")
@click.argument("job_id")
def dlq_retry(job_id: str):
    """Retry a specific job from the Dead Letter Queue.

    Resets the job to 'pending' state with attempts=0,
    making it eligible for worker pickup again.

    \b
    Example:
      queuectl dlq retry job1
    """
    job_repo = JobRepository()

    try:
        job_repo.retry_from_dlq(job_id)
        print_success(f"Job '{job_id}' moved from DLQ back to pending queue")
    except ValueError as e:
        print_error(str(e))
        raise SystemExit(1)
