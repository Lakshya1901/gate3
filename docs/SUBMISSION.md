# Gate 3 · Winter Hacks submission packet

## Short writeup

**Gate 3 coordinates winter night-shelter handoffs near AIIMS Gate 3 in Delhi so outreach volunteers can hold verified space for a whole group—and caretakers can check them in with one 6-character code, with zero beneficiary account, phone, or ID required.**

### The winter problem
On 11 December 2026, Delhi’s DUSIB reported 60 nighttime occupants across three shelters with 60 listed places near AIIMS Gate 3. Shelter 600 reported **26 occupants for 20 places** while Shelters 601 and 550 reported **17/20** each. A volunteer needs a caretaker to confirm that a suitable shelter can take the whole group before anyone sets out. [DUSIB occupancy report](https://delhishelterboard.in/occupancy-report/index-dt.php) · [DUSIB directory](https://delhishelterboard.in/occupancy-report/index-ag2.php)

### How Gate 3 works
- **Bilingual mobile volunteer flow (English & हिंदी)**: Enter a landmark, group size, profile, and access needs. Gate 3 filters and ranks shelters by eligibility, distance, capacity, and verification. If availability changes while a volunteer is choosing, they can refresh for a suitable alternative with the same group details.
- **Single-code caretaker handoff**: Requesting a hold atomically moves places from `Available` → `Held`. After confirmation, the online volunteer can copy the six-character check-in code or open walking directions in English or Hindi. Redeeming the code moves the whole group to `Occupied`. Rejected, cancelled, or expired holds release beds automatically.
- **Operations map & walkthrough**: `/operations` gives dispatchers a live MapLibre cluster view. `/demo` runs both roles side by side locally and links to separate role views for Cognito sign-in on AWS.
- **Joint allocation replay and 1,000-night benchmark.** In the family scenario, nearest-first places **4 people** and the joint plan places **6**. With the same five-minute waves across 1,000 synthetic nights, CP-SAT placed **12,016** people, nearest-first placed **11,708**, and largest-first placed **11,858**. CP-SAT added about 8 metres of average straight-line distance per placed person compared with nearest-first. Largest-first kept 2,808 families together and CP-SAT kept 2,792 together. [Benchmark report](../benchmarks/REPORT.md)

### Built on AWS
- **Verified locally with AWS SDK for Python and DynamoDB Local.** Boto3 `TransactWriteItems` atomically updates the shelter inventory, reservation, retry key, code lookup, and audit trail. Against DynamoDB Local, 20 concurrent requests for three places yielded **3 holds and 17 conflicts**, and 10 identical requests yielded **1 hold and 9 safe replays**. [Transaction results](../benchmarks/TRANSACTIONS.md)
- **Cloud deployment is pending.** The Mumbai project (`ap-south-1`) passed the identity check on 20 December 2026 and its Free Plan reported `NOT_STARTED`. CloudFormation and DynamoDB returned service subscription errors, and Amplify reported incomplete account signup. The CDK stack synthesizes Amplify, Cognito, API Gateway, Lambda, Secrets Manager, EventBridge, DynamoDB, CloudWatch and SNS. [Architecture](ARCHITECTURE.md) · [Deployment runbook](DEPLOYMENT.md)

*Scope note: The DUSIB snapshot is dated historical data; live shelter inventory and coordinates in this hackathon build are synthetic, with operator-verified field testing planned.*

### AI tools used
OpenAI Codex (with the Impeccable design-critique skill) and Gemini assisted with implementation, tests, architecture review, UX refinement, and documentation. All shelter eligibility rules, ranking scores, CP-SAT allocation, and DynamoDB transactions execute deterministically in Python/TypeScript.

## Links and reproduction

- **Public repository**: [https://github.com/Lakshya1901/gate3](https://github.com/Lakshya1901/gate3)
- **Local quickstart**: `./scripts/start-local --production` (starts DynamoDB Local, FastAPI, and Next.js; open `/demo` for the split-screen handoff)
- **YouTube demo video (< 3 min)**: *Add public or unlisted YouTube URL after recording and verifying in a signed-out browser*
- **Hosted AWS demo**: *Add the Amplify URL only after the hosted handoff passes. The organizer accepts a local build using an AWS open-source tool.* [Winter Hacks build brief](https://www.wemakedevs.org/blogs/announcing-winter-hacks#an-open-theme-with-one-aws-requirement)

## 165-second human-narrated video script

Record in **production mode** (`./scripts/start-local --production` or live Amplify URL) with your own voice—no TTS.

Allow five minutes to start the production app and open `/`, `/demo`, `/operations`, `/replay` and the repository. Rehearse the handoff with a synthetic family, then check them out to release the places. Reserve eight minutes for two takes and two minutes to check the audio and legibility of the map and check-in code.

| Time | Visual on screen | Spoken narration |
| --- | --- | --- |
| `0:00–0:20` | Home page (`/`) showing DUSIB bar chart (`26/20`, `17/20`, `17/20`). | *"It’s 11 PM in Delhi winter fog outside AIIMS Gate 3. On December 11, DUSIB reported one shelter crammed at 26 people for 20 beds while two shelters nearby sat at 17 of 20. Families get turned away or split up in the cold. Gate 3 fixes winter shelter handoffs with zero beneficiary ID, phone, or account needed."* |
| `0:20–1:05` | Split-screen `/demo` (390px phone left, Caretaker desk right). Toggle **हिंदी** for 3s, toggle back to English. Request Lotus for a family of 3 + wheelchair → Caretaker confirms → 6-char code appears → Caretaker checks in → beds shift `Available → Held → Occupied`. Flash `/operations` map. | *"Here’s the live handoff. On the phone—available in English and Hindi—a volunteer searches for a family of three with a wheelchair. Gate 3 filters out stale, paused, or inaccessible sites and ranks Lotus first. One tap holds three beds atomically. On the right, the caretaker confirms, generating a six-character code. When the family arrives, one check-in moves all three beds from held to occupied, and the operations map updates immediately."* |
| `1:05–1:40` | `/replay` on **Family packing**. Hit Play, pause at `4` vs `6` checked in. Briefly show `benchmarks/REPORT.md` table. | *"Why not just send everyone to the nearest shelter? Watch the replay: nearest-first fragments beds and leaves a pair stranded—only four placed. Gate 3’s CP-SAT joint allocator preserves pair space and places all six. Across 1,000 simulated nights, it placed 308 more people with zero rule violations and just 8 metres more walk—while honestly noting nearest-first still won 36 nights."* |
| `1:40–2:25` | Run **20 requests, 3 places** and **Lost-response retry** in `/replay`. Keep the DynamoDB Local result visible and show the Boto3 `transact_write_items` call in `backend/gate3/dynamo.py`. | *"Gate 3 uses the AWS SDK for Python. Here it's connected to DynamoDB Local. Twenty requests compete for three places. Three get holds and seventeen get capacity conflicts. If a response is lost, the volunteer can retry and recover the same hold. The transaction updates the ledger and audit trail together."* |
| `2:25–2:45` | Show the GitHub repo and the Gate 3 home page. | *"Shelter counts in the demo are synthetic. The December 11 DUSIB snapshot is historical. The CDK stack, tests, and benchmarks are on GitHub."* |

## Credits and licenses

- AWS SDK for Python (Boto3/Botocore) and AWS CDK — Apache-2.0 (`amazon/dynamodb-local` for local verification).
- Next.js, React, FastAPI, Pydantic, Mangum, PyJWT, `openapi-fetch` — MIT; Uvicorn — BSD-3-Clause; Google OR-Tools — Apache-2.0.
- Manrope & Noto Sans Devanagari via Fontsource — SIL OFL 1.1; Lucide React — ISC; MapLibre GL JS — BSD-3-Clause; CARTO / © OpenStreetMap contributors — ODbL.
- DUSIB nighttime occupancy report (11 Dec 2026) — historical reference only; simulated shelters and coordinates are synthetic.

## Pre-submission checklist (before Sunday Dec 20, 23:59 IST)

- [ ] Verify every team member completed **AWS Builder Center student verification** (mandatory).
- [ ] Push clean `main` to `https://github.com/Lakshya1901/gate3` (no `gate3.bundle`, `.state/`, or `.DS_Store`).
- [ ] Show Boto3 and DynamoDB Local results in the video. If cloud deployment is verified in time, include a hosted handoff and identify the environment on screen.
- [ ] Record 2:45 human-narrated video in `--production` mode, upload to YouTube (Public/Unlisted), verify playback in a signed-out browser.
- [ ] Submit the repo, video URL, and short writeup through the organizer’s [Winter Hacks event page](https://www.wemakedevs.org/aws/winter) before midnight IST.

## Amazon fast-track interview prep

- **Concurrency & Scaling**: Trace the per-shelter revision checks in `TransactWriteItems` and the tenant-run `active#<rescue_id>` guard. Explain why disjoint shelters can commit from the same snapshot and when a read or expiry sweep still spans several shelters.
- **Event-Driven Reliability**: Explain how EventBridge 1-minute sweeps + lazy read-time expiry guarantee an expired lease never consumes capacity, and how DynamoDB Streams → `AuditDelivery` Lambda → Amazon SNS + CloudWatch EMF decouple alerting without storing PII.
- **Security**: Explain Cognito PKCE + Pre-Token Generation Lambda (`gate3_tenant`, `gate3_shelter`) enforcing shelter-scoped caretaker authorization at both API Gateway JWT validation and FastAPI route guards.
- **Optimization**: Explain shared eligibility between the online ranker and CP-SAT batch allocator, and walk through one of the 36 benchmark nights where greedy nearest-first beat wave batching.
