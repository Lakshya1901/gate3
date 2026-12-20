# Local ledger concurrency checks

Before and after runs on the same Mac with Python 3.14, the FastAPI test client,
and DynamoDB Local 2.6.1. Every adapter started from synthetic inventory.
Timings include request handling and the emulator connection. The before run
used `94dc8dc`, where DynamoDB writes compared and incremented the tenant head.

| Adapter and test | n | Before p50 / p95 ms | After p50 / p95 ms | Outcome in both runs | HTTP 5xx |
| --- | ---: | ---: | ---: | --- | ---: |
| SQLite, 20 requests for 3 places | 20 | 81.77 / 125.83 | 48.79 / 60.90 | 3 holds, 17 conflicts | 0 |
| SQLite, 10 identical requests | 10 | 42.96 / 57.49 | 24.42 / 37.62 | 1 hold, 9 safe replays | 0 |
| DynamoDB Local, 20 requests for 3 places | 20 | 593.91 / 607.61 | 606.56 / 616.06 | 3 holds, 17 conflicts | 0 |
| DynamoDB Local, 10 identical requests | 10 | 154.42 / 156.77 | 194.30 / 196.26 | 1 hold, 9 safe replays | 0 |

Both workloads target one shelter. The DynamoDB run was slower in both cases.
SQLite did not change, and its timing variation shows the limits of comparing
two single runs. The earlier 1,345.66 ms DynamoDB race p50 came from a separate
cloud development environment.

The cross-shelter regression submits two writes from one snapshot. Both commit
on disjoint shelters while stale writes to either shelter fail, including a
change limited to its failed-code counter. A reset also rejects stale writes
to the retired run. These are behavioral checks, with no hosted latency claim.

Both adapters passed the exact-deadline check-in versus sweep race with one
expiry event, caretaker scope, duplicate checkout, stale verification and
rejection with an alternative. Deployed latency and authorization remain to
be measured after AWS provisioning.

## 20 December 2026 release verification

Run from the repository root with DynamoDB Local running on port 8010.

```sh
GATE3_TEST_DYNAMO_URL=http://127.0.0.1:8010 .venv/bin/pytest -q -s
```

The full suite passed all 34 tests with zero skips. This run used the FastAPI
test client while other infrastructure checks were running on the same machine.
Use the earlier table for the matched before/after comparison.

| Adapter and test | Requests | p50 / p95 ms | Outcome | HTTP 5xx |
| --- | ---: | ---: | --- | ---: |
| SQLite, 20 requests for 3 places | 20 | 309.29 / 353.92 | 3 holds, 17 conflicts | 0 |
| SQLite, 10 identical requests | 10 | 94.07 / 99.40 | 1 hold, 9 safe replays | 0 |
| DynamoDB Local, 20 requests for 3 places | 20 | 7868.32 / 7992.66 | 3 holds, 17 conflicts | 0 |
| DynamoDB Local, 10 identical requests | 10 | 1344.85 / 1453.64 | 1 hold, 9 safe replays | 0 |
