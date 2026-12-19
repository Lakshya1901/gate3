# Gate 3 architecture

```mermaid
flowchart LR
    V[Volunteer browser]
    C[Caretaker browser]
    O[Dispatcher browser]
    W[Next.js on Amplify]
    JWT[Cognito User Pool]
    API[API Gateway HTTP API]
    F[FastAPI via Mangum on Lambda]
    D[(DynamoDB tenant ledger)]
    E[EventBridge expiry sweep]
    M[CloudWatch EMF metrics]
    A[DynamoDB audit stream Lambda]
    S[Amazon SNS alerts]

    V --> W
    C --> W
    O --> W
    W --> JWT
    W --> API
    API --> F
    F --> D
    E --> D
    F --> M
    D --> A
    A --> M
    A --> S
```

The CDK stack (`infra/app.ts`) deploys the full serverless AWS path in `ap-south-1` (or an account-assigned Region via `GATE3_AWS_REGION`). The verified local path runs the exact same FastAPI workflow and Boto3 `TransactWriteItems` ledger against DynamoDB Local in Docker Compose, with scoped local sessions replacing Cognito. SQLite provides a single compare-and-swap fallback for offline development.

## Access patterns

| Table | Authoritative item | Purpose |
| --- | --- | --- |
| Shelters | Tenant head; tenant-run and shelter ID | Active run pointer; per-shelter storage revision, capacity, intake, verification and rate limits |
| Reservations | Tenant-run and reservation ID; separate active-rescue key | Lifecycle, ownership and duplicate active-placement guard |
| IdempotencyKeys | Tenant-run, actor, operation and client-generated key | Keyed canonical request hash and redacted outcome (TTL cleanup) |
| AuditEvents | Tenant-run, timestamp and event ID | Append-only redacted business events feeding DynamoDB Streams |
| CodeLookups | Tenant-run and shelter-scoped keyed digest | Atomic code registration, expiry and single redemption (TTL cleanup) |

Reservations also maintain a `ByShelterTime` GSI (`KEYS_ONLY`) for shelter queue discovery. The adapter brackets strongly consistent partition reads with checks of the active run and shelter revisions so a transaction crossing those reads forces a retry. Expired holds are reconciled on read and by the 1-minute EventBridge `Expiry` Lambda. Each sweep transaction includes the revisions of every shelter it changes.

## Event-driven operational alerts and telemetry

- **API Telemetry (`Gate3/Handoff`)**: Every Lambda request emits CloudWatch Embedded Metric Format (EMF) `RequestLatency` and `ServerErrors` metrics.
- **Stream Processing (`Gate3/Operations` + Amazon SNS)**: `AuditDelivery` consumes `AuditEvents` DynamoDB Streams, emits EMF business counters (`AuditRecordsProcessed`, `HandoffsCompleted`, `HoldsExpired`, `CapacityDiscrepancies`, `AlertsPublished`), and publishes redacted zero-PII operational alerts to the `ShelterAlerts` Amazon SNS topic whenever a hold expires, a capacity discrepancy is flagged, or a shelter pauses intake.

## Shelter-level write concurrency

Each handoff transaction compares and increments the storage revision of each affected shelter. This revision also advances for confirmation and failed-code counters, while the public inventory version advances with inventory changes. New reservation, active-rescue, idempotency, code lookup and audit keys are conditional inserts in the same transaction. The active-rescue and retry keys retain tenant-run scope, so requests for the same group or retry key still contend across shelters.

The local demo reset atomically advances `HEAD` and retires the old run's shelter items. Regular writes touch only their affected shelter items and workflow records. Existing shelter rows without a storage revision acquire one on first write, and older discrepancy and failed-code state is read from `HEAD` until that shelter has been updated. An upgrade of an existing tenant requires stopping writers that still use the old tenant revision.

The adapter still queries the small pilot's entire run partition. At city scale, scoped queue reads and sharded expiry would reduce read work. [Local transaction measurements](../benchmarks/TRANSACTIONS.md)

Operational data requires its own tenant and an explicit dataset label. The provisioner creates only synthetic tenants. The dated DUSIB historical table lives in `frontend/lib/historical.json` and never enters the live ledger.
