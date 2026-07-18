"""List command — list jobs filtered by state."""

import click

from queuectl.db.job_repository import JobRepository
from queuectl.utils.formatters import (
    format_table,
    truncate,
    ICON_LIST,
    JOB_COMPACT_HEADERS,
)


VALID_STATES = ("pending", "processing", "completed", "failed", "dead")


@click.command("list")
@click.option(
    "--state",
    required=True,
    type=click.Choice(VALID_STATES, case_sensitive=False),
    help="Filter jobs by state",
)
def list_jobs(state: str):
    """List jobs filtered by state.

    \b
    Examples:
      queuectl list --state pending
      queuectl list --state completed
      queuectl list --state dead
    """
    job_repo = JobRepository()
    jobs = job_repo.get_by_state(state)

    click.echo()
    click.echo(click.style(f"  {ICON_LIST} Jobs with state: {state.upper()}", bold=True))
    click.echo()

    if not jobs:
        click.echo(f"  No jobs found with state '{state}'")
        click.echo()
        return

    rows = []
    for job in jobs:
        rows.append([
            str(job["id"]),
            truncate(str(job["command"]), 35),
            str(job["attempts"]),
            str(job["created_at"]),
            str(job["updated_at"]),
        ])

    click.echo(format_table(JOB_COMPACT_HEADERS, rows))
    click.echo()
    click.echo(f"  Total: {len(jobs)} job(s)")
    click.echo()
