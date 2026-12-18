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
    M[CloudWatch metrics]
    A[DynamoDB audit stream]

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
```

The CloudFormation template describes the AWS path. The verified local path
runs the same FastAPI workflow and DynamoDB transactions, with Docker Compose
serving DynamoDB Local and synthetic sessions replacing Cognito. SQLite uses
one compare-and-swap record as the development fallback.

## Access patterns

| Table | Authoritative item | Purpose |
| --- | --- | --- |
| Shelters | Tenant head; tenant-run and shelter ID | Consistent tenant revision, available/held/occupied counts, intake and verification |
| Reservations | Tenant-run and reservation ID; separate active-rescue key | Lifecycle, ownership and duplicate active-placement guard |
| IdempotencyKeys | Tenant-run, actor, operation and client-generated key | Keyed canonical request hash and redacted outcome |
| AuditEvents | Tenant-run, timestamp and event ID | Append-only redacted business events and durable delivery stream |
| CodeLookups | Tenant-run and shelter-scoped keyed digest | Atomic code registration, expiry and single redemption through reservation state |

Reservations also have a by-shelter-and-time index for discovery. The adapter
reads authoritative partitions consistently and rechecks the tenant head, then
conditionally updates the head and affected records in one transaction.
Competing writers reread and retry transient conflicts. Capacity decisions use
the authoritative counts plus the same eligibility filter as recommendations.
An expired reservation never consumes places after reconciliation. TTL cleans
up retry and lookup records later.

The current transaction adapter reads the bounded tenant-run partitions. This
keeps the demo’s consistency model simple and is why local concurrency timings
can exceed one second. Partition growth and query volume need evaluation before
any larger rollout.

Operational data requires its own tenant and an explicit dataset label. The
provisioner makes only synthetic tenants. The historical table lives in the
frontend facts file and never enters the ledger.
