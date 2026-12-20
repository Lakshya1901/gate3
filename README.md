# Gate 3

Gate 3 is a shelter-handoff simulation near AIIMS Gate 3 in Delhi. A volunteer
finds verified space for a whole group, including any access needs, and waits
for a caretaker to confirm before setting out. One six-character code checks
in the group together. The group needs no account, ID or phone.

## Run the two-role demo

Install Python 3.12 or newer (`pyproject.toml` sets `>=3.12`), [uv](https://docs.astral.sh/uv/), Node.js 22 or newer,
npm and Docker Compose v2. From the repository root, run

```sh
./scripts/start-local --production
```

Open the [split-screen handoff](http://localhost:3000/demo). The starter installs
locked dependencies and starts DynamoDB Local on port 8010, FastAPI on port
8011, and the production Next.js build on port 3000. The shelter inventory and
map pins are synthetic.

[Handoff and concurrency proof](benchmarks/TRANSACTIONS.md) ·
[1,000-night allocation benchmark](benchmarks/REPORT.md) ·
[AWS deployment status](#ledger-and-verification) ·
[Submission and rehearsal](docs/SUBMISSION.md)

### Try the handoff

1. On Volunteer, choose the default three-person family, select wheelchair access and select **Find shelters**.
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
resetting. For a SQLite run from the start, use
`GATE3_STORAGE=sqlite ./scripts/start-local --production`. DynamoDB Local data
lives in memory until the container stops. SQLite state and the demo signing
key live in `.state/`. To stop DynamoDB Local, run `docker compose down`.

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

**Hosted AWS status.** On 20 December 2026 at 04:53 UTC, STS confirmed the
project identity in Asia Pacific (Mumbai), `ap-south-1`, and the service
preflight blocked provisioning. A subsequent session check also returned
`NoCredentials` on the local `.state/aws-cli` profile, so no live AWS deploy
was performed. The walkthrough and transaction timings use DynamoDB Local.
[Exact AWS errors](docs/SUBMISSION.md#aws-preflight) ·
[AWS deployment runbook](docs/DEPLOYMENT.md)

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
capacity discrepancies. Note on Python versions: the Lambda container image
and the 1,000-night benchmark (`benchmarks/REPORT.md`) use Python 3.12
(`3.12.14`), while the local Mac `.venv` and `benchmarks/TRANSACTIONS.md`
before/after checks ran on Python 3.14 (`3.14.10`). For the browser smoke check,
start a fresh simulation, then run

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

**Licenses.** AWS SDK for Python (Boto3/Botocore) and AWS CDK (Apache-2.0);
local verification uses `amazon/dynamodb-local`. Next.js, React, FastAPI,
Pydantic, Mangum, PyJWT and `openapi-fetch` (MIT); Uvicorn (BSD-3-Clause);
Google OR-Tools (Apache-2.0). Manrope and Noto Sans Devanagari via Fontsource
(SIL OFL 1.1); Lucide React (ISC); MapLibre GL JS (BSD-3-Clause).

**AI tools used.** OpenAI Codex (with the Impeccable design-critique skill) and
Gemini assisted with implementation, tests, architecture review, UX refinement
and documentation. The running app uses explicit eligibility rules, a scored
ranker, OR-Tools CP-SAT and DynamoDB transactions.

## Replay, operations and submission

The home view pairs the handoff with dated historical evidence. Use `/replay` for
synchronized allocation playback, fixture cases, and the disposable local
race, retry and expiry demonstrations. Use `/operations` for the MapLibre
cluster and the inventory list. The default Positron basemap comes from
[OpenFreeMap](https://openfreemap.org/quick_start/) and credits
[OpenMapTiles](https://openmaptiles.org/docs/terminology/attribution/) (CC BY 4.0) and
[OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL).
An available Amazon Location style can be configured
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
