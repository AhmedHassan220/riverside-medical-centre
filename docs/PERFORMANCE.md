# Phase 5 — Synthetic query and index evidence

**Measured:** 26 November 2026 on an Ubuntu/Linux workstation,
Python 3.12.3, a temporary SQLite database, one process (not concurrent load).

**Data:** 400 fictional patients, 24 professionals, and 1,200 synthetic
appointments. 75 warm-cache timing samples per operation.
The input generator is reproducible in `scripts/performance.py`.

| Query/operation | Median (ms) | p95 (ms) | Max (ms) |
|---|---:|---:|---:|
| Patient name search | 0.662 | 0.707 | 0.761 |
| Appointments filtered by professional | 0.661 | 0.714 | 0.745 |
| Dashboard counts/recent appointments | 1.492 | 1.554 | 1.577 |
| Grouped operational reports | 2.273 | 2.319 | 2.333 |

Reproduce on your own computer:

```bash
python scripts/performance.py --samples 75
```

The `EXPLAIN QUERY PLAN` lookup used the indexed access path:

```text
SEARCH appointments USING INDEX idx_appointments_professional_time (professional_id=? AND start_at>?)
```

The generator checks `PRAGMA integrity_check` and
`PRAGMA foreign_key_check` after loading. Six named indexes are
present on appointments, patients and audit data.

**Interpretation:** These are illustrative local SQLite query latencies,
not web-page response times or measurements under concurrent users.
The numbers are hardware-specific and change with dataset size, cache,
storage and user activity. They do not establish throughput, security,
availability or readiness for a production medical environment.
