# Gate 3

Gate 3 is a shelter-handoff simulation near AIIMS Gate 3 in Delhi. A volunteer
requests one shelter for a group. A caretaker confirms the hold and checks the
group in with a short code. The group needs no account, ID or phone.

## Run locally

Install Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js 22 or newer,
npm and Docker Compose v2. From the repository root, run

```sh
./scripts/start-local
```

Open [Volunteer](http://localhost:3000/volunteer) and
[Caretaker](http://localhost:3000/shelter) in two windows. The starter installs
locked dependencies, starts DynamoDB Local on loopback port 8010, starts the
API on loopback port 8011 and serves Next.js on port 3000. Use
`./scripts/start-local --production` to build and serve production assets. For
the SQLite fallback, run `GATE3_STORAGE=sqlite ./scripts/start-local`.
DynamoDB Local data lives in memory until the container stops. SQLite state
and the generated demo signing key live in `.state/`.

### Try the handoff

1. On Volunteer, choose the default three-person family and select **Find shelters**.
2. Select **Request hold** at Lotus Night Shelter. The ledger moves three places from available to held.
3. On Caretaker, stay at Lotus and select **Confirm hold**. The volunteer receives the code on the next refresh.
4. Enter the code on Caretaker and select **Verify and check in**. Both screens show the group checked in. The ledger moves the same three places from held to occupied.
5. Select **Start another group** on Volunteer to return to the form. The caretaker can check out the original group when it leaves.
6. To try rejection, start a request, decline it in Caretaker, and search again on Volunteer to select an alternative.

The app polls every 1.7–1.8 seconds. The default hold is 20 minutes. Use
`GATE3_LEASE_SECONDS=15 ./scripts/start-local` for a short demo. Leases expire
on access at the server and release their places once. Public TLS and a
production identity provider are outside this local setup. The demo role
selector issues scoped, expiring simulation sessions.

An interrupted hold keeps the original request key for **Retry hold**.
Check-in and new holds need a connection. The screens flag last-reported
inventory and hide the volunteer code until live status is available again.

Reset the default simulation and invalidate its sessions without restarting the app.
For a practice session or recording, use a fresh simulation. Seeded counts age
past the 90-minute verification cutoff if the demo has been running unattended.
Use an isolated run when other people are sharing the ledger.

```sh
GATE3_STORAGE=dynamo PYTHONPATH=backend .venv/bin/python -m gate3 reset-demo
```

Set `GATE3_STORAGE=sqlite` for the SQLite demo. Reload each open view after
resetting. To stop DynamoDB Local, run `docker compose down`.

## Evidence and eligibility

The **Historical** card uses DUSIB nighttime occupancy for 11 December 2026.
Codes 600, 601 and 550 reported 26, 17 and 17 against listed capacities of 20
each. The directory classifies each as General. The comparison shows uneven
occupancy without establishing simultaneous vacancies or transfer feasibility.
[Occupancy report](https://delhishelterboard.in/occupancy-report/index-dt.php) · [Shelter directory](https://delhishelterboard.in/occupancy-report/index-ag2.php)

Historical evidence is read-only in `frontend/lib/historical.json`.
`backend/data/simulation.json` seeds the separate **Simulation** ledger with
synthetic sites, access features and coordinates. The **Operator-verified**
dataset is unavailable in this release. Both adapters run in the **Local**
environment.

The server rejects paused intake, verification 90 minutes old or older, an
incompatible policy, unmet access requirements and insufficient capacity.
General accepts every explicitly selected profile. Family, Women and Men
accept their corresponding profiles. Each request keeps the whole group at
one site. Available places are counts.
Distance is straight-line from the chosen landmark to a synthetic coordinate.

Lower scores rank higher. The score adds distance in metres, a 250-point
penalty for using scarce capacity, five points for every whole projected
occupancy percentage point above 80, and one point per minute since
verification. Access capacity is scarce for groups without access needs.
The family-size penalty applies when a group under three would use enough
places to leave fewer than three free. Options more than 350 metres beyond
the nearest eligible site rank after those within that range. Shelter ID
breaks ties and the API returns up to three choices.

## Ledger and verification

See the [API contract](backend/CONTRACT.md) and [OpenAPI schema](backend/openapi.json).
The schema generates the browser's API types. DynamoDB Local uses consistent tenant-partition reads and per-shelter revisions in transactions that commit inventory, reservation, code, retry and audit changes together. SQLite persists the same logical ledger in one compare-and-swap record.

**Hosted AWS status.** The CDK stack targets Asia Pacific (Mumbai), `ap-south-1`. The project identity passed AWS STS preflight on 20 December 2026. AWS service access blocked provisioning, so the walkthrough and transaction timings below use the local stack. [AWS deployment runbook](docs/DEPLOYMENT.md)

```sh
uv sync --locked
.venv/bin/ruff check backend tests
.venv/bin/pytest -q
docker compose up -d
GATE3_TEST_DYNAMO_URL=http://127.0.0.1:8010 .venv/bin/pytest -q
npm --prefix frontend ci
npm --prefix frontend run typecheck
npm --prefix frontend run build
```

The DynamoDB tests create isolated synthetic runs in a dedicated suite table prefix. Each adapter checks
handoff, scope, stale inventory, policy rejection, replay, the last-place
race, exact-deadline expiry, rejection with an alternative, checkout and
capacity discrepancies. For the browser smoke check, start a fresh simulation,
then run

```sh
uv run --with playwright playwright install chromium
uv run --with playwright python tests/browser_smoke.py
```

Set `GATE3_CHROMIUM_PATH` to use a system Chromium binary. Set
`GATE3_BASE_URL` to override the smoke check origin.

To regenerate the contract after a backend change, run

```sh
PYTHONPATH=backend .venv/bin/python -m gate3 openapi > backend/openapi.json
npm --prefix frontend run api:types
```

Manrope is distributed under the SIL Open Font License through Fontsource.
Noto Sans Devanagari uses the same license and serves the Hindi volunteer view.
Lucide icons are distributed under the ISC license.

## Replay, operations and submission

The home view opens on the dated historical evidence. Use `/replay` for
synchronized allocation playback, fixture cases, and the disposable local
race, retry and expiry demonstrations. Use `/operations` for the MapLibre
cluster and the inventory list. The default basemap is CARTO with underlying
OpenStreetMap data. An available Amazon Location style can be configured
through `NEXT_PUBLIC_GATE3_MAP_STYLE`. The simulation places its own synthetic
site markers independently of the basemap's source.

- [Architecture and access patterns](docs/ARCHITECTURE.md)
- [AWS setup, cost assumptions and teardown](docs/DEPLOYMENT.md)
- [1,000-night allocation benchmark](benchmarks/REPORT.md)
- [Local transaction verification and latency](benchmarks/TRANSACTIONS.md)
- [Impeccable critique and implemented fixes](docs/DESIGN-CRITIQUE.md)
- [Submission checklist, writeup and recording plan](docs/SUBMISSION.md)
- [Volunteer and caretaker usability session](docs/FIELD-TEST.md)

The repository includes project hooks in `.codex/hooks.json`. Impeccable
needs its skill installed in the project and Codex trust for both hooks.
