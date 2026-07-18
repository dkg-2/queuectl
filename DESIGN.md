# QueueCTL — Design Notes

## Why SQLite?

I needed persistent storage that handles concurrent access from multiple worker processes. The main options I considered:

**JSON files** — Simple, but concurrent writes from workers would need manual file locking. One bad write could corrupt the whole file. Not worth the risk.

**Redis / PostgreSQL** — Overkill. The assignment asks for a self-contained CLI tool, and requiring an external database server adds deployment friction for no real benefit at this scale.

**SQLite** — Ships with Python, zero config, ACID transactions, and handles concurrent access through its locking mechanism. With WAL mode enabled and a `busy_timeout` of 5 seconds, it works well for a handful of worker processes hitting the same database.

The database lives at `~/.queuectl/queuectl.db` so it survives process restarts.

## Preventing Duplicate Job Processing

This was the trickiest concurrency problem. If two workers poll at the same time, they could both grab the same pending job.

The fix is `BEGIN IMMEDIATE` transactions:

```python
conn.execute("BEGIN IMMEDIATE")
# Acquires a RESERVED lock — only ONE connection can hold this.
# Other workers block (up to busy_timeout) or get SQLITE_BUSY.

row = conn.execute(
    "SELECT id FROM jobs WHERE state = 'pending' ORDER BY created_at LIMIT 1"
).fetchone()

conn.execute(
    "UPDATE jobs SET state = 'processing', locked_by = ? WHERE id = ?",
    (worker_id, row["id"])
)
conn.execute("COMMIT")
```

The key insight is that `BEGIN IMMEDIATE` grabs a write lock *before* the SELECT, so the read-then-update is atomic. No external locking needed.

## Worker Shutdown (Cross-Platform)

On Linux you'd normally send SIGTERM to workers. That doesn't work on Windows — `signal.signal(SIGTERM, ...)` behaves differently and `os.kill` with signals is limited.

Instead, I use a database flag:

1. `queuectl worker stop` flips each worker's DB status to `'stopping'`
2. Workers check their own status column every poll cycle
3. When a worker sees it's been asked to stop, it finishes the current job and exits cleanly

If a worker doesn't respond within 30 seconds, it gets force-killed via `taskkill` (Windows) or `SIGKILL` (Unix) as a fallback.

## Why Separate Processes?

Workers are spawned as separate OS processes (`subprocess.Popen`), not threads.

- No GIL — actual parallelism
- A crash in one worker doesn't take down the others
- Clean PID-based management — easy to track and kill
- Workers outlive the CLI process (they're detached)

## Backoff

The retry delay follows `base ^ attempts` seconds. With the default base of 2:

| Attempt | Delay |
|---------|-------|
| 1       | 2s    |
| 2       | 4s    |
| 3       | 8s    |

I didn't add jitter. In production you'd want `delay * random(0.5, 1.5)` to avoid thundering herd, but for this assignment pure exponential is simpler and easier to verify in tests.

## Click for CLI

I used Click instead of argparse mainly because:

- Command groups map naturally to `worker start/stop` and `dlq list/retry`
- `--help` is auto-generated from docstrings
- Built-in type validation
- Colored output via `click.style()`

It's one runtime dependency, which felt like a good tradeoff vs. building all that from scratch with argparse.

## Testing Approach

| Layer | What it covers |
|-------|---------------|
| Unit | Repositories and retry logic in isolation (temp DB per test) |
| Integration | Full workflows — enqueue, process, retry, DLQ transitions |
| E2E | CLI commands invoked through Click's test runner |

The most important test: 5 threads try to acquire the same job simultaneously. Exactly one succeeds. This validates the `BEGIN IMMEDIATE` locking.
