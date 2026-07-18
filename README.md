# QueueCTL

A CLI-based background job queue system with worker processes, exponential backoff retry, and a Dead Letter Queue (DLQ).

Built with Python 3.10+, SQLite, and Click.

---

## Setup

### Prerequisites

- Python 3.10 or later
- pip

### Install

```bash
git clone https://github.com/dkg-2/queuectl.git
cd queuectl

# install in dev mode
pip install -e .

# optional: install test dependencies
pip install -r requirements-dev.txt
```

Once installed, the `queuectl` command should be available. If it's not on your PATH, you can always use:

```bash
python -m queuectl.cli <command>
```

Verify it works:

```bash
queuectl --version
queuectl --help
```

---

## Usage

### Enqueue jobs

```bash
# simple job
queuectl enqueue '{"command":"echo hello"}'

# with a custom ID and retry limit
queuectl enqueue '{"id":"my-job","command":"python script.py","max_retries":5}'
```

Output:

```
  [OK] Job enqueued: my-job
     Command:     python script.py
     Max Retries: 5
```

### Start/stop workers

```bash
queuectl worker start --count 3
#  [OK] Started 3 worker(s)
#     - worker-a1b2c3d4 (PID: 12345)
#     - worker-e5f6g7h8 (PID: 12346)
#     - worker-i9j0k1l2 (PID: 12347)

queuectl worker stop
#  Stopping 3 worker(s)...
#  [OK] Stopped 3 worker(s)
```

### Check queue status

```bash
queuectl status
```

```
  [#] Job Queue Status
  -------------------------
   Pending           5
   Processing        2
   Completed        12
   Failed            1
   Dead (DLQ)        0
  -------------------------
   Total            20

  [W] Active Workers: 3
     - worker-a1b2c3d4 (PID: 12345, since 2025-11-04T10:30:00Z)
     - worker-e5f6g7h8 (PID: 12346, since 2025-11-04T10:30:00Z)
     - worker-i9j0k1l2 (PID: 12347, since 2025-11-04T10:30:00Z)
```

### List jobs by state

```bash
queuectl list --state pending
queuectl list --state completed
queuectl list --state dead
```

```
  [=] Jobs with state: PENDING

  ID          Command           Attempts    Created At            Updated At
  ----------  ----------------  ----------  --------------------  --------------------
  job1        echo hello world  0           2025-11-04T10:30:00Z  2025-11-04T10:30:00Z
  job2        sleep 5           0           2025-11-04T10:31:00Z  2025-11-04T10:31:00Z

  Total: 2 job(s)
```

### Dead Letter Queue

```bash
queuectl dlq list

# retry a job from the DLQ
queuectl dlq retry job3
#  [OK] Job 'job3' moved from DLQ back to pending queue
```

### Configuration

```bash
queuectl config set max-retries 5
queuectl config set backoff-base 3
queuectl config set poll-interval 2000

queuectl config get max-retries
#  max-retries = 5
```

| Key | Default | Description |
|-----|---------|-------------|
| `max-retries` | `3` | How many times to retry before DLQ |
| `backoff-base` | `2` | Base for `delay = base^attempts` |
| `poll-interval` | `1000` (ms) | How often workers check for jobs |

---

## Architecture

### How it works

```
┌─────────────────────────────────────────────────┐
│                  CLI (Click)                      │
│  enqueue │ worker │ status │ list │ dlq │ config  │
└────────────────────┬────────────────────────────┘
                     │
          ┌──────────┴──────────┐
          │    Command Handlers  │
          └──────────┬──────────┘
                     │
     ┌───────────────┼───────────────┐
     │               │               │
┌────┴────┐   ┌──────┴─────┐  ┌─────┴──────┐
│ Services │   │ Repositories│  │   Worker    │
│ Executor │   │ Job, Config │  │  Processes  │
│ Retry    │   │ Worker     │  │  (subprocess)│
│ Manager  │   └──────┬─────┘  └─────┬──────┘
└────┬────┘          │               │
     └───────────────┼───────────────┘
                     │
              ┌──────┴──────┐
              │   SQLite DB  │
              │ (~/.queuectl │
              │  /queuectl   │
              │    .db)      │
              └─────────────┘
```

### Job lifecycle

```
                    ┌─────────┐
    enqueue ───────>│ pending │
                    └────┬────┘
                         │ worker picks it up
                    ┌────┴─────┐
                    │processing│
                    └────┬─────┘
                   ╱           ╲
          exit=0  ╱             ╲  exit≠0
        ┌────────┴──┐    ┌──────┴──────┐
        │ completed  │    │   failed    │◄─────┐
        └────────────┘    │(retryable)  │      │
                          └──────┬──────┘      │
                                 │ backoff     │
                                 │ expires     │
                                 └─────────────┘
                                 │
                          (max retries hit)
                                 │
                          ┌──────┴──────┐
                          │    dead     │
                          │   (DLQ)     │
                          └──────┬──────┘
                                 │ dlq retry
                          ┌──────┴──────┐
                          │   pending   │
                          └─────────────┘
```

### Data persistence

Everything lives in a SQLite database at `~/.queuectl/queuectl.db`. I went with SQLite over flat JSON files because it gives you ACID transactions and proper locking without any external dependencies. WAL mode is enabled so workers can read concurrently while one writes.

### How workers avoid duplicate processing

Workers use `BEGIN IMMEDIATE` transactions when acquiring jobs. This takes a write lock at the start of the transaction, so only one worker can grab a given job even if multiple poll at the same instant.

### Project structure

```
src/queuectl/
├── cli.py                  # entry point, command registration
├── commands/
│   ├── enqueue.py
│   ├── worker.py
│   ├── status.py
│   ├── list_jobs.py
│   ├── dlq.py
│   └── config.py
├── worker/
│   └── worker_process.py   # standalone worker loop
├── services/
│   ├── job_executor.py     # runs shell commands
│   ├── retry_service.py    # backoff math
│   └── worker_manager.py   # spawn/stop workers
├── db/
│   ├── database.py         # SQLite init + connection
│   ├── job_repository.py   # job CRUD + state transitions
│   ├── config_repository.py
│   └── worker_repository.py
└── utils/
    ├── logger.py
    └── formatters.py       # table rendering, colored output
```

---

## Assumptions & Trade-offs

1. **SQLite instead of JSON files** — JSON would need manual file-locking to handle concurrent workers. SQLite handles that natively with transactions.

2. **DB-flag shutdown instead of OS signals** — Workers poll a `status` column in the database rather than listening for SIGTERM. This sidesteps the fact that Windows doesn't support Unix signals, so the same code works everywhere.

3. **Polling, not pub/sub** — Workers poll the database on a configurable interval. For the scale this is designed for (single machine, handful of workers), polling is simpler and works fine with SQLite's single-writer model.

4. **One runtime dependency** — Only `click` is needed. Everything else (sqlite3, subprocess, logging, uuid) comes from Python's standard library.

5. **Processes, not threads** — Each worker is a separate OS process spawned via `subprocess.Popen`. This means real parallelism, crash isolation, and no GIL issues.

6. **No jitter on backoff** — The delay is a clean `base^attempts` without random jitter. In a bigger system you'd add jitter to prevent thundering herd, but here it keeps things predictable and easier to test.

7. **FIFO ordering** — Jobs are processed in `created_at` order. There's no priority system.

---

## Testing

### Setup

```bash
pip install -r requirements-dev.txt
```

### Run tests

```bash
# everything
python -m pytest tests/ -v

# just unit tests
python -m pytest tests/unit/ -v

# integration tests (full workflows with temp DB)
python -m pytest tests/integration/ -v

# end-to-end CLI tests
python -m pytest tests/e2e/ -v
```

### What the tests cover

| Scenario | How it's verified |
|----------|-------------------|
| Job completes successfully | Enqueue `echo hello`, assert state → `completed` |
| Failed job retries and hits DLQ | Enqueue `exit 1`, check attempts exhausted, state → `dead` |
| No duplicate processing | 10 jobs, 3 workers, each job processed exactly once |
| Bad commands don't crash workers | Enqueue invalid command, verify clean failure |
| Data survives restart | Enqueue, reinitialize repo, verify data persists |

### Manual smoke test

```bash
queuectl enqueue '{"id":"t1","command":"echo hello"}'
queuectl enqueue '{"id":"t2","command":"sleep 2"}'
queuectl enqueue '{"id":"t3","command":"exit 1"}'
queuectl status
queuectl worker start --count 2
# wait ~20 seconds
queuectl status
queuectl list --state completed
queuectl dlq list
queuectl dlq retry t3
queuectl worker stop
```

---

## CLI Demo

> A video recording of the CLI demo is available at: [Drive Link](https://drive.google.com/file/d/1Ti_DZbP7oX9H8AgRqljx81Hp6ckqs4ZA/view?usp=drive_link)

---

## License

Built as part of the Flam Backend Developer Internship Assignment.
