# Local ledger concurrency checks

One run with Python 3.12 against the FastAPI test client on the Cloud computer.
Every adapter started from synthetic inventory. Timings include request
handling in that client and, for DynamoDB Local, the connection to the local
database container.

| Adapter and test | n | p50 ms | p95 ms | Outcome | HTTP 5xx |
| --- | ---: | ---: | ---: | --- | ---: |
| SQLite, 20 requests for 3 places | 20 | 106.67 | 115.40 | 3 holds, 17 conflicts | 0 |
| SQLite, 10 identical requests | 10 | 45.54 | 50.29 | 1 hold, 9 safe replays | 0 |
| DynamoDB Local, 20 requests for 3 places | 20 | 1,345.66 | 1,353.79 | 3 holds, 17 conflicts | 0 |
| DynamoDB Local, 10 identical requests | 10 | 375.34 | 384.25 | 1 hold, 9 safe replays | 0 |

Both adapters passed the exact-deadline check-in versus sweep race with one
expiry event, caretaker scope, duplicate checkout, stale verification and
rejection with an alternative. These figures are local. Deployed latency and
authorization remain to be measured after AWS provisioning.
