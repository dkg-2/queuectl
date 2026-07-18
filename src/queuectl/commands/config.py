"""Config command — manage configuration settings."""

import click

from queuectl.db.config_repository import ConfigRepository
from queuectl.utils.formatters import print_success, print_error


@click.group()
def config():
    """Manage configuration settings.

    \b
    Supported keys:
      max-retries   — Max retry attempts before DLQ (integer, default: 3)
      backoff-base  — Base for exponential backoff (float, default: 2)
      poll-interval — Worker poll interval in ms (integer, default: 1000)
    """
    pass


@config.command("set")
@click.argument("key")
@click.argument("value")
def config_set(key: str, value: str):
    """Set a configuration value.

    \b
    Examples:
      queuectl config set max-retries 5
      queuectl config set backoff-base 3
      queuectl config set poll-interval 2000
    """
    config_repo = ConfigRepository()
    try:
        config_repo.set(key, value)
        print_success(f"Config set: {key} = {value}")
    except ValueError as e:
        print_error(str(e))
        raise SystemExit(1)


@config.command("get")
@click.argument("key")
def config_get(key: str):
    """Get a configuration value.

    \b
    Examples:
      queuectl config get max-retries
      queuectl config get backoff-base
    """
    config_repo = ConfigRepository()
    try:
        value = config_repo.get(key)
        click.echo(f"  {key} = {value}")
    except ValueError as e:
        print_error(str(e))
        raise SystemExit(1)
