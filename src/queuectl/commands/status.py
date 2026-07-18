"""Status command — show queue overview and active workers."""

import click

from queuectl.db.job_repository import JobRepository
from queuectl.db.worker_repository import WorkerRepository
from queuectl.utils.formatters import ICON_CHART, ICON_WORKER


@click.command()
def status():
    """Show summary of all job states and active workers.

    \b
    Example:
      queuectl status
    """
    job_repo = JobRepository()
    worker_repo = WorkerRepository()

    # Clean up stale worker records
    worker_repo.cleanup_dead()

    counts = job_repo.get_counts_by_state()
    workers = worker_repo.get_running()
    total = sum(counts.values())

    click.echo()
    click.echo(click.style(f"  {ICON_CHART} Job Queue Status", bold=True))
    click.echo("  " + "-" * 25)

    # Job state counts with color coding
    state_colors = {
        "pending": "yellow",
        "processing": "cyan",
        "completed": "green",
        "failed": "red",
        "dead": "magenta",
    }

    state_labels = {
        "pending": "Pending",
        "processing": "Processing",
        "completed": "Completed",
        "failed": "Failed",
        "dead": "Dead (DLQ)",
    }

    for state in ("pending", "processing", "completed", "failed", "dead"):
        count = counts.get(state, 0)
        label = state_labels[state]
        color = state_colors[state]
        count_str = click.style(str(count).rjust(5), fg=color, bold=count > 0)
        click.echo(f"   {label:<14}{count_str}")

    click.echo("  " + "-" * 25)
    click.echo(f"   {'Total':<14}{str(total).rjust(5)}")
    click.echo()

    # Worker status
    worker_count = len(workers)
    worker_color = "green" if worker_count > 0 else "yellow"
    click.echo(
        click.style(
            f"  {ICON_WORKER} Active Workers: {worker_count}",
            fg=worker_color,
            bold=True,
        )
    )

    if workers:
        for w in workers:
            click.echo(f"     - {w['id']} (PID: {w['pid']}, since {w['started_at']})")

    click.echo()
