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
| Shelters | Tenant head; tenant-run and shelter ID | Consistent tenant revision, available/held/occupied counts, intake and verification |
| Reservations | Tenant-run and reservation ID; separate active-rescue key | Lifecycle, ownership and duplicate active-placement guard |
| IdempotencyKeys | Tenant-run, actor, operation and client-generated key | Keyed canonical request hash and redacted outcome (TTL cleanup) |
| AuditEvents | Tenant-run, timestamp and event ID | Append-only redacted business events feeding DynamoDB Streams |
| CodeLookups | Tenant-run and shelter-scoped keyed digest | Atomic code registration, expiry and single redemption (TTL cleanup) |

Reservations also maintain a `ByShelterTime` GSI (`KEYS_ONLY`) for shelter queue discovery. On every write, the adapter reads authoritative partitions consistently, verifies the tenant head revision, and conditionally updates the head and changed items in a single `TransactWriteItems` call. Competing writers re-read and retry transient conflicts. Expired holds are reconciled on read and by the 1-minute EventBridge `Expiry` Lambda so stale leases never consume beds.

## Event-driven operational alerts and telemetry

- **API Telemetry (`Gate3/Handoff`)**: Every Lambda request emits CloudWatch Embedded Metric Format (EMF) `RequestLatency` and `ServerErrors` metrics.
- **Stream Processing (`Gate3/Operations` + Amazon SNS)**: `AuditDelivery` consumes `AuditEvents` DynamoDB Streams, emits EMF business counters (`AuditRecordsProcessed`, `HandoffsCompleted`, `HoldsExpired`, `CapacityDiscrepancies`, `AlertsPublished`), and publishes redacted zero-PII operational alerts to the `ShelterAlerts` Amazon SNS topic whenever a hold expires, a capacity discrepancy is flagged, or a shelter pauses intake.

## Scaling beyond single-cluster pilots (per-shelter locking)

For this 4-day winter cluster pilot (4–10 nearby shelters around AIIMS Gate 3), locking mutations on a tenant-level `HEAD` revision keeps cross-shelter invariants and consistent snapshot reads simple to verify—at the cost of serializing concurrent writes across shelters (~1.3s p50 under 20-way contention on local DynamoDB).

To scale to city-wide Delhi operations (200+ DUSIB shelters):
1. Replace the tenant-wide `HEAD` condition with **per-shelter optimistic locking** (`#version = :expected` on the target `Shelters` item) inside `TransactWriteItems`, alongside `attribute_not_exists(pk)` on `Reservations` (`active#<rescue_id>`), `IdempotencyKeys`, and `CodeLookups`.
2. Switch `inventory()` and `recommend()` to eventually consistent per-cluster queries backed by a GSI on `cluster_id`, reserving `ConsistentRead=True` strictly for the target shelter during `hold` and `check_in`.
3. Partition `Expiry` sweeps by shelter shard rather than scanning tenant heads.

Operational data requires its own tenant and an explicit dataset label. The provisioner creates only synthetic tenants. The dated DUSIB historical table lives in `frontend/lib/historical.json` and never enters the live ledger.
