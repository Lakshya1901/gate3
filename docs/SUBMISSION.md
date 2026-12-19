# Gate 3 · Winter Hacks submission packet

## Short writeup

**Gate 3 coordinates winter night-shelter handoffs near AIIMS Gate 3 in Delhi so outreach volunteers can hold verified space for a whole group—and caretakers can check them in with one 6-character code, with zero beneficiary account, phone, or ID required.**

### The winter problem
On 11 December 2026, Delhi’s DUSIB reported 60 nighttime occupants across three shelters with 60 listed places near AIIMS Gate 3: Shelter 600 reported **26 occupants for 20 places** while Shelters 601 and 550 reported **17/20** each ([DUSIB occupancy report](https://delhishelterboard.in/occupancy-report/index-dt.php) · [DUSIB directory](https://delhishelterboard.in/occupancy-report/index-ag2.php)). Without real-time holds, volunteers walk families in winter fog into full shelters or split groups across sites.

### How Gate 3 works
- **Bilingual mobile volunteer flow (English & हिंदी)**: Enter a landmark, group size, profile, and accessibility needs (wheelchair / step-free). Gate 3 filters out paused, incompatible, full, or stale (>90 min unverified) shelters and ranks options by distance, scarcity preservation, utilisation, and freshness.
- **Single-code caretaker handoff**: Requesting a hold atomically moves places from `Available` → `Held`. The caretaker confirms the hold, issuing a 6-character HMAC-derived code to the volunteer. On arrival, redeeming the code moves the whole group to `Occupied` together. Rejected, cancelled, or expired holds release beds automatically.
- **Operations map & split-screen walkthrough**: `/operations` gives dispatchers a live MapLibre cluster view, and `/demo` runs the 390px volunteer phone and caretaker desk side-by-side in one tab.
- **Joint allocation replay & 1,000-night benchmark**: On the synchronized family-packing scenario, nearest-first places **4 people** while Gate 3’s OR-Tools CP-SAT joint allocator places **6** by keeping pair capacity intact. Across 1,000 seeded nights, CP-SAT placed **12,016 vs 11,708 people** (+308 placed, 281 wins, 683 ties, 36 losses, 0 constraint violations) with only +8m average straight-line walk ([Benchmark report](../benchmarks/REPORT.md)).

### Built on AWS
- **Transactional DynamoDB Ledger**: Boto3 `TransactWriteItems` atomically updates `Shelters`, `Reservations` (with a `ByShelterTime` GSI and `active#<rescue_id>` duplicate guard), `IdempotencyKeys` (TTL), `CodeLookups` (TTL), and `AuditEvents`. In contention testing, 20 concurrent requests for 3 places yielded **3 holds and 17 clean conflicts** (0 oversells, 0 HTTP 5xx), and 10 identical retries yielded **1 hold and 9 safe idempotent replays** ([Transaction results](../benchmarks/TRANSACTIONS.md)).
- **Full Serverless CDK Stack (`infra/app.ts`)**: AWS Amplify Hosting, Amazon Cognito (PKCE + Pre-Token Generation Lambda injecting `gate3_tenant` and `gate3_shelter` claims), API Gateway HTTP API (JWT authorizer + access logs), Docker Lambda (`FastAPI` via `Mangum`), Secrets Manager, EventBridge (1-minute lease expiry sweep), and **DynamoDB Streams → Lambda → Amazon SNS (`ShelterAlerts`) + CloudWatch EMF metrics** (`Gate3/Handoff`, `Gate3/Operations`) ([Architecture](ARCHITECTURE.md) · [Deployment runbook](DEPLOYMENT.md)).

*Scope note: The DUSIB snapshot is dated historical data; live shelter inventory and coordinates in this hackathon build are synthetic, with operator-verified field testing planned.*

### AI tools used
OpenAI Codex (with the Impeccable design-critique skill) and Gemini assisted with implementation, tests, architecture review, UX refinement, and documentation. All shelter eligibility rules, ranking scores, CP-SAT allocation, and DynamoDB transactions execute deterministically in Python/TypeScript.

## Links and reproduction

- **Public repository**: [https://github.com/Lakshya1901/gate3](https://github.com/Lakshya1901/gate3)
- **Local quickstart**: `./scripts/start-local --production` (starts DynamoDB Local, FastAPI, and Next.js; open `/demo` for the split-screen handoff)
- **YouTube demo video (< 3 min)**: *Add public or unlisted YouTube URL after recording and verifying in a signed-out browser*
- **Hosted AWS demo**: *Add Amplify `WebOrigin` URL after running `cdk deploy Gate3` and `verify_aws.py`*

## 165-second human-narrated video script

Record in **production mode** (`./scripts/start-local --production` or live Amplify URL) with your own voice—no TTS.

| Time | Visual on screen | Spoken narration |
| --- | --- | --- |
| `0:00–0:20` | Home page (`/`) showing DUSIB bar chart (`26/20`, `17/20`, `17/20`). | *"It’s 11 PM in Delhi winter fog outside AIIMS Gate 3. On December 11, DUSIB reported one shelter crammed at 26 people for 20 beds while two shelters nearby sat at 17 of 20. Families get turned away or split up in the cold. Gate 3 fixes winter shelter handoffs with zero beneficiary ID, phone, or account needed."* |
| `0:20–1:05` | Split-screen `/demo` (390px phone left, Caretaker desk right). Toggle **हिंदी** for 3s, toggle back to English. Request Lotus for a family of 3 + wheelchair → Caretaker confirms → 6-char code appears → Caretaker checks in → beds shift `Available → Held → Occupied`. Flash `/operations` map. | *"Here’s the live handoff. On the phone—available in English and Hindi—a volunteer searches for a family of three with a wheelchair. Gate 3 filters out stale, paused, or inaccessible sites and ranks Lotus first. One tap holds three beds atomically. On the right, the caretaker confirms, generating a six-character code. When the family arrives, one check-in moves all three beds from held to occupied, and the operations map updates immediately."* |
| `1:05–1:40` | `/replay` on **Family packing**. Hit Play, pause at `4` vs `6` checked in. Briefly show `benchmarks/REPORT.md` table. | *"Why not just send everyone to the nearest shelter? Watch the replay: nearest-first fragments beds and leaves a pair stranded—only four placed. Gate 3’s CP-SAT joint allocator preserves pair space and places all six. Across 1,000 simulated nights, it placed 308 more people with zero rule violations and just 8 metres more walk—while honestly noting nearest-first still won 36 nights."* |
| `1:40–2:25` | Architecture diagram + live AWS proof (run Last-place race & Lost-response retry in `/replay` or live AWS Console showing DynamoDB tables, CloudWatch EMF logs, EventBridge expiry sweep, and SNS `ShelterAlerts` topic). | *"Under the hood, Gate 3 runs on AWS: Amplify, Cognito with custom role and shelter claims, API Gateway, Lambda, EventBridge expiry sweeps, and a 5-table DynamoDB transactional ledger. When 20 volunteers race for 3 beds, Boto3 `TransactWriteItems` grants exactly 3 holds and 17 clean conflicts—zero oversells. When a dropped signal retries the same request 10 times, idempotency keys return the original hold safely. DynamoDB Streams push redacted alerts to Amazon SNS and CloudWatch metrics."* |
| `2:25–2:45` | GitHub repo + live URL + clean closing shot of Gate 3 home. | *"Shelter counts here are synthetic for the hackathon alongside the real December 11 DUSIB snapshot, and the full CDK stack, tests, and benchmarks are open on GitHub. Thanks for watching Gate 3."* |

## Credits and licenses

- AWS SDK for Python (Boto3/Botocore) and AWS CDK — Apache-2.0 (`amazon/dynamodb-local` for local verification).
- Next.js, React, FastAPI, Pydantic, Mangum, PyJWT, `openapi-fetch` — MIT; Uvicorn — BSD-3-Clause; Google OR-Tools — Apache-2.0.
- Manrope & Noto Sans Devanagari via Fontsource — SIL OFL 1.1; Lucide React — ISC; MapLibre GL JS — BSD-3-Clause; CARTO / © OpenStreetMap contributors — ODbL.
- DUSIB nighttime occupancy report (11 Dec 2026) — historical reference only; simulated shelters and coordinates are synthetic.

## Pre-submission checklist (before Sunday Dec 20, 23:59 IST)

- [ ] Verify every team member completed **AWS Builder Center student verification** (mandatory).
- [ ] Push clean `main` to `https://github.com/Lakshya1901/gate3` (no `gate3.bundle`, `.state/`, or `.DS_Store`).
- [ ] (Recommended) Deploy CDK stack (`cd infra && npx cdk deploy Gate3 ...`) and capture 30s of real AWS Console/CloudWatch/SNS proof.
- [ ] Record 2:45 human-narrated video in `--production` mode, upload to YouTube (Public/Unlisted), verify playback in a signed-out browser.
- [ ] Submit repo, video URL, and short writeup on `https://www.wemakedevs.org/aws/winter/submit` before midnight IST.

## Amazon fast-track interview prep

- **Concurrency & Scaling**: Trace `TransactWriteItems` across `Shelters`, `Reservations` (`active#<rescue_id>`), `IdempotencyKeys`, `CodeLookups`, and `AuditEvents`. Explain the trade-off of the pilot tenant `HEAD` lock vs. per-shelter `#version` sharding for 200+ shelters.
- **Event-Driven Reliability**: Explain how EventBridge 1-minute sweeps + lazy read-time expiry guarantee an expired lease never consumes capacity, and how DynamoDB Streams → `AuditDelivery` Lambda → Amazon SNS + CloudWatch EMF decouple alerting without storing PII.
- **Security**: Explain Cognito PKCE + Pre-Token Generation Lambda (`gate3_tenant`, `gate3_shelter`) enforcing shelter-scoped caretaker authorization at both API Gateway JWT validation and FastAPI route guards.
- **Optimization**: Explain shared eligibility between the online ranker and CP-SAT batch allocator, and walk through one of the 36 benchmark nights where greedy nearest-first beat wave batching.
