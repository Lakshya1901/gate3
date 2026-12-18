# Phase 1 API

See [OpenAPI](openapi.json) for the generated schema. Routes are under `/api`.
All inventory is seeded from Simulation fixtures. Historical source observations
live in their own read-only file. Operator-verified is reserved for a separate
dataset. The storage adapter always reports the Local environment.

| Route | Session | Body or result |
| --- | --- | --- |
| POST /demo/session | Local sandbox | `{"role":"caretaker","shelter_id":"lotus"}` or `{"role":"volunteer"}` |
| GET /shelters | Either | Inventory, filtered to the caretaker's assigned shelter |
| POST /recommendations | Volunteer | `{"landmark":"gate3","size":3,"stay_together":true,"profile":"family","access":["wheelchair"]}` |
| POST /holds | Volunteer | Recommendation inputs plus `rescue_id` and the selected `shelter_id` |
| GET /reservations/{id} | Owner or assigned caretaker | Reservation, server clock, code for owner when confirmed and valid |
| GET /shelters/{id}/queue | Assigned caretaker | Held, confirmed and checked-in reservations |
| POST /reservations/{id}/confirm or /reject | Assigned caretaker | Transition |
| POST /reservations/{id}/cancel | Owner | Transition |
| POST /reservations/{id}/checkout | Assigned caretaker | Transition |
| POST /shelters/{id}/check-in | Assigned caretaker | `{"code":"7F3KMZ"}` |
| POST /shelters/{id}/verify | Assigned caretaker | `{"capacity":12,"occupied":6}` |
| POST /shelters/{id}/walk-ins | Assigned caretaker | `{"size":1}` |
| POST /shelters/{id}/intake | Assigned caretaker | `{"paused":true}` |

Use `Authorization: Bearer <demo token>` and a fresh `Idempotency-Key` on
every ledger mutation. Reuse the operation key and payload after a transport
failure. A successful command or a recorded state-changing error retry returns the original redacted result and
`X-Idempotent-Replay: true`. Refresh the current reservation separately.
Recommendation requests are read-only and generate an anonymous rescue ID.
Request, hold and check-in keep the group whole. A hold starts its 20-minute
lease immediately. A confirmed reservation enables owner-only code retrieval.

Success is a typed payload. Example transition is
`{"reservation":{"id":"93e21e91-ff15-4e11-95e2-8e352c37450c","rescue_id":"d5f35a87-b33c-4267-a79f-fe621860b984","alias":"G3-FE6218","shelter_id":"lotus","shelter_name":"Lotus Night Shelter","requirements":{"landmark":"gate3","size":3,"stay_together":true,"profile":"family","access":["wheelchair"]},"status":"held","created_at":"2026-12-17T05:00:00Z","updated_at":"2026-12-17T05:00:00Z","expires_at":"2026-12-17T05:20:00Z"},"server_time":"2026-12-17T05:00:00Z","code":null}`.

Errors are shaped as `{"code":"placement_unavailable","message":"Choose another shelter.","reasons":["insufficient_capacity"]}`.
Common responses include 401 (session missing, expired or reset), 403
(role/shelter scope), 404 (unknown or inaccessible resource), 409 (changed key
payload, invalid transition, conflict or discrepancy), 410 (expired grant),
422 (invalid input), 429 (rate-limited code attempts) and 503 (contention or
storage failure). Use a fresh key if the volunteer chooses a different option.
Audit entries store event UUID, action, shelter, actor, server time, correlation
ID and state changes. They exclude codes and beneficiary information. For example,
`{"id":"b67d2d75-d8d5-4470-97da-a81deb56eb3a","action":"confirmed","shelter_id":"lotus","actor":"6f2657ecf0de4f1b920c6cd3741e8f3d","at":"2026-12-17T05:09:00Z","correlation_id":"0dd33d2776e640528422e90717156229","reservation_id":"93e21e91-ff15-4e11-95e2-8e352c37450c","before":"held","after":"confirmed"}`.

The local runtime issues role-scoped sessions only for simulation. The AWS
runtime validates Cognito access tokens and derives tenant, role and shelter
from admin-managed claims. Dispatcher inventory and placement access stays
within the authenticated tenant.
