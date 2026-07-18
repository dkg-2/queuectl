"""Worker command — start and stop worker processes."""

import click

from queuectl.services.worker_manager import WorkerManager
from queuectl.utils.formatters import print_success, print_error, print_warning


@click.group()
def worker():
    """Manage worker processes.

    Workers are background processes that poll the job queue,
    execute commands, and handle retries automatically.
    """
    pass


@worker.command("start")
@click.option(
    "--count",
    default=1,
    type=int,
    help="Number of workers to start (default: 1)",
)
def worker_start(count: int):
    """Start one or more worker processes.

    \b
    Examples:
      queuectl worker start
      queuectl worker start --count 3
    """
    if count <= 0:
        print_error("Worker count must be a positive integer")
        raise SystemExit(1)

    if count > 10:
        print_warning("Starting more than 10 workers is not recommended")

    manager = WorkerManager()

    try:
        started = manager.start_workers(count)
        pids = [str(w["pid"]) for w in started]
        print_success(f"Started {len(started)} worker(s)")
        for w in started:
            click.echo(f"     • {w['id']} (PID: {w['pid']})")
    except Exception as e:
        print_error(f"Failed to start workers: {e}")
        raise SystemExit(1)


@worker.command("stop")
def worker_stop():
    """Gracefully stop all running workers.

    Workers will finish their current job before stopping.

    \b
    Example:
      queuectl worker stop
    """
    manager = WorkerManager()

    # Check if there are any active workers
    active = manager.get_active_workers()
    if not active:
        print_warning("No active workers found")
        return

    click.echo(f"  Stopping {len(active)} worker(s)...")

    try:
        count = manager.stop_workers(timeout=30.0)
        print_success(f"Stopped {count} worker(s)")
    except Exception as e:
        print_error(f"Error stopping workers: {e}")
        raise SystemExit(1)
