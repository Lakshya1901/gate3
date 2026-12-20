# Gate 3 · Winter Hacks submission packet

## Short writeup

**Gate 3 helps winter outreach volunteers near AIIMS Gate 3 in Delhi find shelter for a whole group. A caretaker confirms the space before anyone sets out and checks the group in with one six-character code. The group needs no account, phone or ID.**

### The winter problem
On 11 December 2026, Delhi’s DUSIB reported 60 nighttime occupants across three shelters with 60 listed places near AIIMS Gate 3. Shelter 600 reported **26 occupants for 20 places** while Shelters 601 and 550 reported **17/20** each. The aggregate cannot establish whether one suitable shelter can take a particular group together. [DUSIB occupancy report](https://delhishelterboard.in/occupancy-report/index-dt.php) · [DUSIB directory](https://delhishelterboard.in/occupancy-report/index-ag2.php)

### How Gate 3 works
- **Bilingual mobile search in English and हिंदी.** Enter a landmark, group size, profile and access needs. Compare ranked shelters in a list or select a pin on the map of eligible shelters. Refresh the results with the same group details if availability changes.
- **One check-in code for the whole group.** A request moves places from available to held in one transaction. Once the caretaker confirms, the online volunteer can copy the six-character code or open walking directions. The directions in this demonstration use synthetic locations. Redeeming the code moves the whole group to occupied. Rejection, cancellation and expiry release the held places.
- **Shared inventory.** Select a shelter on `/operations` to see available, held and occupied places alongside active arrivals. `/demo` runs both roles side by side locally. The AWS export links to separate roles for Cognito sign-in.
- **Joint allocation replay and 1,000-night benchmark.** The volunteer screen ranks shelters for one group at a time. In the separate wave simulation, the family scenario places **4 people** with nearest-first and **6** with CP-SAT. Using the same five-minute waves across 1,000 synthetic nights, CP-SAT placed **12,016** people, nearest-first placed **11,708**, and largest-first placed **11,858**. Against nearest-first, CP-SAT placed **308** more with **7.53 m** more average straight-line distance per placed person. Nearest-first placed more people on **36 nights**. Largest-first kept **2,808** families together and CP-SAT kept **2,792** together. [Benchmark report](../benchmarks/REPORT.md)

### Built on AWS
- **Verified locally with AWS SDK for Python and DynamoDB Local.** Boto3 `TransactWriteItems` atomically updates the shelter inventory, reservation, retry key, code lookup, and audit trail. Against DynamoDB Local, 20 concurrent requests for three places yielded **3 holds and 17 conflicts**, and 10 identical requests yielded **1 hold and 9 safe replays**. [Transaction results](../benchmarks/TRANSACTIONS.md)
- **Cloud deployment is pending.** Service activation blocked provisioning during the Mumbai AWS preflight. The CDK stack synthesizes Amplify, Cognito, API Gateway, Lambda, Secrets Manager, EventBridge, DynamoDB, CloudWatch and SNS. [Architecture](ARCHITECTURE.md) · [Deployment runbook](DEPLOYMENT.md)

The DUSIB snapshot is historical. The handoff ledger, shelter coordinates and allocation benchmark use synthetic fixtures. [Operator field testing](FIELD-TEST.md) is planned.

### AI tools used
OpenAI Codex (with the Impeccable design-critique skill) and Gemini assisted with implementation, tests, architecture review, UX refinement and documentation. The running application uses explicit eligibility rules, a scored ranker, OR-Tools CP-SAT and DynamoDB transactions.

## AWS preflight

20 December 2026 at 04:53 UTC in `ap-south-1`. STS confirmed the AWS project identity. The following service checks blocked provisioning.

| Service check | Error | AWS response |
| --- | --- | --- |
| CloudFormation `ListStacks` | `OptInRequired` | The AWS Access Key Id needs a subscription for the service |
| DynamoDB `ListTables` | `SubscriptionRequiredException` | The AWS Access Key Id needs a subscription for the service |
| Amplify `ListApps` | `UnauthorizedException` | Please complete sign-up for your AWS Account and ensure a payment method has been added. |

A subsequent session check also returned `NoCredentials` on the local `.state/aws-cli` profile, so no live AWS deploy was performed. CDK synthesis and DynamoDB Local are local checks only, not hosted AWS deployments.

## Links and reproduction

- [Public GitHub repository](https://github.com/Lakshya1901/gate3)
- Run `./scripts/start-local --production`, then open the [split-screen handoff](http://localhost:3000/demo).
- YouTube link pending. Add the public or unlisted link after checking playback in a signed-out browser.
- Hosted AWS proof pending. The organizer accepts a local build using an AWS open-source tool. [Winter Hacks build brief](https://www.wemakedevs.org/blogs/announcing-winter-hacks#an-open-theme-with-one-aws-requirement)

## 165-second human-narrated video script

Use human narration and the production build. Start with fresh DynamoDB Local inventory. Open `/`, `/demo`, `/operations`, `/replay` and the public repository before the take. In `/operations`, select Lotus. In `/replay`, have a second tab ready with the lost-response retry result. Open the 10-request concurrency table in benchmarks/TRANSACTIONS.md alongside it. Let the code and the inventory receipt remain visible long enough to read. Check the family out after rehearsal and confirm the initial counts have returned.

Allow fifteen minutes after the production app is ready for one dry run, two takes and a check of the audio and legibility. If the hosted handoff is verified, rehearse it with separate signed-in browser profiles for the volunteer, caretaker and dispatcher. Use the AWS proof narration below for verified hosted footage and label any local evidence shown alongside it.

| Time | Visual on screen | Spoken narration |
| --- | --- | --- |
| `0:00–0:15` | Show the dated DUSIB chart on `/` and point out `26/20, 17/20, 17/20`. | “Delhi’s December shelter report shows uneven occupancy near AIIMS Gate Three. Can a volunteer find one suitable shelter for all three members of a family tonight?” |
| `0:15–1:25` | Open `/demo`. Toggle **हिंदी** and return to English. Select wheelchair access and **Find shelters**. Request Lotus for three. Show the waiting state, confirm on the desk and enter the six-character code. Keep the receipt visible, then show Lotus in `/operations` after refresh. The fresh fixture goes from `6/0/6` to `3/3/6` to `3/0/9` in available/held/occupied places. | “Here’s the handoff with a synthetic family. The volunteer can use it in Hindi or English. One person uses a wheelchair, so let’s search for three places with wheelchair access. Lotus has enough recently verified space. Requesting the hold sets aside three places. We wait for the caretaker to confirm before anyone sets out. Now the phone shows the code. The family shares it at the desk, and one check-in moves all three places from held to occupied. After refresh, Operations shows nine occupied places at Lotus. The family needed no account or ID.” |
| `1:25–1:55` | In `/replay`, play **Family packing** and pause at **4 vs 6**. Put the benchmark table on screen (`12,016` vs `11,708`, `+308`, `+7.53 m`, `36` nearest-first wins) with the synthetic scope and trade-offs. | “Search ranks shelter options for one group. This separate replay optimizes five-minute waves. Nearest-first places four people here. CP-SAT places six. Across a thousand synthetic nights it placed 308 more, adding about seven and a half metres of straight-line distance per person placed. Nearest-first still placed more people on 36 nights.” |
| `1:55–2:30` | Run **20 requests, 3 places** and show the **Lost-response retry** result. Show the 10-request row in the transaction report. Keep the DynamoDB Local adapter label visible and show `transact_write_items` in `backend/gate3/dynamo.py`. | “Here Boto3, the AWS SDK for Python, writes to DynamoDB Local. All twenty requests compete for three places. Three get holds and seventeen get capacity conflicts. Ten identical requests yield one hold and nine safe replays. The transaction keeps capacity, the reservation and its audit record consistent, even if a response is lost.” |
| `2:30–2:45` | Show the public GitHub repository and its proof links. | “These shelters and coordinates are synthetic. The December eleventh occupancy report is historical. The repo has the one-command demo, tests, benchmarks and AWS deployment runbook.” |

**AWS proof narration for verified hosted footage.** Show the HTTPS origin, successful check-in and redacted AWS evidence for the same run. “This handoff is running on Amplify with Cognito sign-in. API Gateway and Lambda send the hold and the check-in to DynamoDB. Here is the transaction result and the matching CloudWatch metrics.” Name scheduled expiry or SNS publication only if their evidence was verified. Keep local race and retry numbers labelled DynamoDB Local unless measured on AWS.

## Credits and licenses

- AWS SDK for Python (Boto3/Botocore) and AWS CDK (Apache-2.0). Local verification uses the `amazon/dynamodb-local` image.
- Next.js, React, FastAPI, Pydantic, Mangum, PyJWT and `openapi-fetch` (MIT), Uvicorn (BSD-3-Clause) and Google OR-Tools (Apache-2.0).
- Manrope and Noto Sans Devanagari via Fontsource (SIL OFL 1.1), Lucide React (ISC) and MapLibre GL JS (BSD-3-Clause).
- The Positron basemap is served by [OpenFreeMap](https://openfreemap.org/quick_start/). Credit [OpenMapTiles](https://openmaptiles.org/docs/terminology/attribution/) (CC BY 4.0 schema) and [OpenStreetMap contributors](https://www.openstreetmap.org/copyright) (ODbL data).
- DUSIB nighttime occupancy report (11 Dec 2026) — historical reference only; simulated shelters and coordinates are synthetic.

## Pre-submission checklist (before Sunday Dec 20, 23:59 IST)

- [ ] Verify every team member completed **AWS Builder Center student verification** (mandatory).
- [ ] Push clean `main` to `https://github.com/Lakshya1901/gate3` (no `gate3.bundle`, `.state/`, or `.DS_Store`).
- [ ] Show Boto3 and DynamoDB Local results in the video. If cloud deployment is verified in time, include a hosted handoff and identify the environment on screen.
- [ ] Record 2:45 human-narrated video in `--production` mode, upload to YouTube (Public/Unlisted), verify playback in a signed-out browser.
- [ ] Submit the repo, video URL, and short writeup through the organizer’s [Winter Hacks event page](https://www.wemakedevs.org/aws/winter) before midnight IST.

## Amazon fast-track interview prep

- Trace the per-shelter revision checks in `TransactWriteItems` and the tenant-run `active#<rescue_id>` guard. Explain why disjoint shelters can commit from the same snapshot and when reads or expiry sweeps still cross several shelters.
- Explain the planned one-minute EventBridge sweep and expiry before reusing capacity. Trace operational events from DynamoDB Streams to the `AuditDelivery` Lambda, SNS and CloudWatch EMF.
- Explain how Cognito PKCE, the Pre-Token Generation Lambda and API Gateway JWT validation identify the actor. Show how the FastAPI guards use `gate3_tenant` and `gate3_shelter` to enforce caretaker scope.
- Explain shared eligibility between the online ranker and CP-SAT wave allocator. Walk through one of the 36 synthetic nights where nearest-first placed more people.
