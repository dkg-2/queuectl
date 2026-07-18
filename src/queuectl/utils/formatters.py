"""CLI output formatting utilities for QueueCTL."""

import sys
import click


def _supports_unicode() -> bool:
    """Check if the terminal supports Unicode characters."""
    try:
        if sys.platform == "win32":
            # Check if the console encoding supports Unicode
            encoding = sys.stdout.encoding or "ascii"
            return encoding.lower() in ("utf-8", "utf8", "utf-16", "utf-32")
        return True
    except Exception:
        return False


# Use ASCII fallbacks on Windows terminals that don't support Unicode
_UNICODE = _supports_unicode()

ICON_SUCCESS = "[OK]" if not _UNICODE else "\u2705"
ICON_ERROR = "[ERR]" if not _UNICODE else "\u274c"
ICON_WARNING = "[WARN]" if not _UNICODE else "\u26a0\ufe0f"
ICON_INFO = "[i]" if not _UNICODE else "\u2139\ufe0f"
ICON_CHART = "[#]" if not _UNICODE else "\U0001f4ca"
ICON_LIST = "[=]" if not _UNICODE else "\U0001f4cb"
ICON_SKULL = "[X]" if not _UNICODE else "\U0001f480"
ICON_WORKER = "[W]" if not _UNICODE else "\U0001f477"


def format_table(headers: list[str], rows: list[list[str]], min_width: int = 10) -> str:
    """Render a formatted table for CLI output.

    Args:
        headers: Column header names.
        rows: List of rows, each row is a list of string values.
        min_width: Minimum column width.

    Returns:
        Formatted table string.
    """
    if not rows:
        return "  (no results)"

    # Calculate column widths
    col_widths = [max(min_width, len(h)) for h in headers]
    for row in rows:
        for i, val in enumerate(row):
            if i < len(col_widths):
                col_widths[i] = max(col_widths[i], len(str(val)))

    # Build header
    header_line = "  ".join(h.ljust(col_widths[i]) for i, h in enumerate(headers))
    separator = "  ".join("-" * col_widths[i] for i in range(len(headers)))

    # Build rows
    row_lines = []
    for row in rows:
        cells = []
        for i, val in enumerate(row):
            if i < len(col_widths):
                cells.append(str(val).ljust(col_widths[i]))
            else:
                cells.append(str(val))
        row_lines.append("  ".join(cells))

    return f"  {header_line}\n  {separator}\n" + "\n".join(f"  {line}" for line in row_lines)


def truncate(text: str, max_len: int = 40) -> str:
    """Truncate text with ellipsis if too long."""
    if not text:
        return ""
    if len(text) <= max_len:
        return text
    return text[: max_len - 3] + "..."


def print_success(message: str) -> None:
    """Print a success message in green."""
    click.echo(click.style(f"  {ICON_SUCCESS} {message}", fg="green"))


def print_error(message: str) -> None:
    """Print an error message in red."""
    click.echo(click.style(f"  {ICON_ERROR} {message}", fg="red"), err=True)


def print_warning(message: str) -> None:
    """Print a warning message in yellow."""
    click.echo(click.style(f"  {ICON_WARNING} {message}", fg="yellow"))


def print_info(message: str) -> None:
    """Print an informational message in blue."""
    click.echo(click.style(f"  {ICON_INFO} {message}", fg="blue"))


def format_job_row(job: dict) -> list[str]:
    """Format a job dict into a table row."""
    return [
        str(job.get("id", "")),
        truncate(str(job.get("command", "")), 35),
        str(job.get("state", "")),
        str(job.get("attempts", 0)),
        str(job.get("max_retries", 3)),
        str(job.get("created_at", "")),
        str(job.get("updated_at", "")),
    ]


JOB_TABLE_HEADERS = ["ID", "Command", "State", "Attempts", "Max Retries", "Created At", "Updated At"]

JOB_COMPACT_HEADERS = ["ID", "Command", "Attempts", "Created At", "Updated At"]
