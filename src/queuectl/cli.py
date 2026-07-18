"""QueueCTL CLI entry point and command routing."""

import click

from queuectl.db.database import init_db
from queuectl.commands.enqueue import enqueue
from queuectl.commands.worker import worker
from queuectl.commands.status import status
from queuectl.commands.list_jobs import list_jobs
from queuectl.commands.dlq import dlq
from queuectl.commands.config import config


@click.group()
@click.version_option(version="1.0.0", prog_name="queuectl")
def cli():
    """QueueCTL — Background Job Queue Manager.

    A CLI-based job queue system with worker processes,
    exponential backoff retry, and Dead Letter Queue (DLQ).
    """
    # Initialize the database on every invocation (idempotent)
    init_db()


# Register all commands and command groups
cli.add_command(enqueue)
cli.add_command(worker)
cli.add_command(status)
cli.add_command(list_jobs, name="list")
cli.add_command(dlq)
cli.add_command(config)


def main():
    """Main entry point for the CLI."""
    cli()


if __name__ == "__main__":
    main()
