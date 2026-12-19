# Gate 3 · Winter Hacks submission draft

## Short writeup

**Gate 3 helps Delhi winter outreach volunteers request one shelter for a whole group and gives caretakers a single handoff from temporary hold to check-in.**

On 11 December 2026, Delhi’s DUSIB reported 60 nighttime occupants across three sites with 60 listed places. One site reported 26 occupants against a listed capacity of 20. This snapshot raised a question about uneven occupancy. The demo uses separate synthetic availability, accessibility features and coordinates. [DUSIB occupancy report](https://delhishelterboard.in/occupancy-report/index-dt.php) · [DUSIB shelter directory](https://delhishelterboard.in/occupancy-report/index-ag2.php)

A volunteer enters a landmark, group size and access needs. Gate 3 filters out incompatible, stale or full shelters. A caretaker confirms a temporary hold and redeems a six-character code when the group arrives. The group needs no beneficiary account, phone or ID. A rejected or expired hold releases the places and lets the volunteer search again.

The AWS SDK for Python (Boto3) drives DynamoDB Local in the verified demo. Conditional transactions update inventory, the reservation and audit records together. At the synthetic Lotus shelter, the hold moved three places from available to held, and check-in moved them to occupied. In a local contention test, 20 requests for three places produced three holds and 17 conflicts. Ten identical requests produced one hold and nine safe replays. AWS CDK synthesized an optional cloud stack for API Gateway, Cognito, Lambda, DynamoDB, EventBridge, CloudWatch and Amplify. Hosted AWS verification is pending. [Transaction results](../benchmarks/TRANSACTIONS.md) · [Architecture](ARCHITECTURE.md)

The synchronized family replay places four people with nearest-first and six with joint allocation. Across 1,000 generated nights, CP-SAT placed 12,016 people versus 11,708 for nearest-first under the same five-minute wave policy. It won on 281 nights, tied on 683 and lost on 36. It also increased average straight-line distance per placed person from 395 to 403 metres. The benchmark measures synthetic allocation only. The demo uses simulated inventory and consenting usability sessions are planned. [Benchmark report](../benchmarks/REPORT.md) · [Field-test script](FIELD-TEST.md)

OpenAI Codex assisted with implementation, tests, documentation and interface iteration. The Impeccable skill supported separate design and detector reviews in two Codex subagents. The application ranks and allocates deterministically using code and OR-Tools CP-SAT. [Design critique](DESIGN-CRITIQUE.md)

## Links and reproduction

- [Public repository](https://github.com/Lakshya1901/gate3) contains the project and its event-window history.
- [Local demo instructions](../README.md#run-locally) start the Boto3 and DynamoDB Local workflow. Play the two roles in separate browser sessions and use a fresh synthetic ledger.
- **YouTube video** · Add the public or unlisted URL after recording and verifying it in a signed-out browser.
- **Hosted demo, if verified** · Add the tested URL and reviewer access instructions. Keep the demo tenant synthetic and keep credentials out of the public packet. [Deployment runbook](DEPLOYMENT.md)

## Credits and licenses

- AWS SDK for Python (Boto3 and Botocore) and AWS CDK, Apache-2.0. The local demo uses AWS’s distributed `amazon/dynamodb-local` image for development testing. [Boto3 license](https://github.com/boto/boto3/blob/develop/LICENSE) · [AWS CDK license](https://github.com/aws/aws-cdk/blob/main/LICENSE) · [DynamoDB Local documentation](https://docs.aws.amazon.com/amazondynamodb/latest/developerguide/DynamoDBLocal.html)
- Next.js, React, FastAPI, Pydantic, Mangum, PyJWT and `openapi-fetch`, MIT. Uvicorn, BSD-3-Clause. Google OR-Tools, Apache-2.0. Versions and dependencies are recorded in the project manifests and lockfiles.
- Manrope via Fontsource, SIL OFL 1.1. Lucide React icons, ISC. MapLibre GL JS, BSD-3-Clause. Default basemap by CARTO with © OpenStreetMap contributors data, ODbL. [Manrope license](https://github.com/google/fonts/blob/main/ofl/manrope/OFL.txt) · [Lucide license](https://lucide.dev/license) · [MapLibre license](https://github.com/maplibre/maplibre-gl-js/blob/main/LICENSE.txt) · [CARTO terms](https://carto.com/legal) · [OpenStreetMap attribution](https://www.openstreetmap.org/copyright)
- Noto Sans Devanagari via Fontsource, SIL OFL 1.1. [Font license](https://github.com/google/fonts/blob/main/ofl/notosansdevanagari/OFL.txt)
- DUSIB supplies historical occupancy counts and shelter categories. The synthetic shelters, access labels and map markers in the demo are fictional. [DUSIB data](https://delhishelterboard.in/occupancy-report/index-dt.php)

## 170-second recording plan

| Seconds | Show on screen |
| --- | --- |
| 0–15 | Show the dated DUSIB comparison and the challenge of keeping a group together on a winter night. Keep **Historical** visible. |
| 15–50 | On a phone-sized screen, search and request a hold. On the caretaker screen, confirm it, redeem the code and show the same group checked in on both screens. Keep **Simulation** and the environment label visible. |
| 50–90 | Play the same family wave under both policies. Pause at four versus six placed, then show that some generated nights favored nearest-first. |
| 90–125 | Show the running DynamoDB Local container and the Boto3 transaction call. Run the contention and identical-retry demonstrations and show their actual results. |
| 125–150 | If the cloud deployment is verified, trace one redacted synthetic request through the deployed API and DynamoDB-backed audit. Otherwise, show a real local expiry or decline and the released places on both screens. Label the environment on footage. |
| 150–170 | Show the benchmark scope, the simulation limitation and the repository URL. Name the usability check as planned if it is still pending. |

Capture stills of the historical chart, the completed mobile handoff, the replay comparison and the AWS proof for the environment used. The recording carries the working evidence. [Winter Hacks overview and judging criteria](https://www.wemakedevs.org/aws/winter#judging)

## Owner checklist

- [ ] Confirm that every team member registered separately, checked in and qualifies as an 18+ university student in India. Complete mandatory AWS Builder Center student verification. If seeking an Amazon fast-track interview, check its separate 2027/2028 and pre-event verification terms. [Official rules](https://www.wemakedevs.org/aws/winter/rules)
- [ ] Publish the actual event-window work in the public repository. Check the history against the opening at 08:00 IST on 17 December 2026. Confirm the project license and add any missing provenance, licenses, human contributions or AI coding tools. Check that secrets and private data are absent. [Official rules and schedule](https://www.wemakedevs.org/aws/winter/rules) · [Winter Hacks overview](https://www.wemakedevs.org/aws/winter)
- [ ] Record working AWS usage and all judged features in the video. For a verified cloud deployment, update the cloud-status sentence with the observed region and test result. Keep local benchmark results labeled local and include hosted measurements separately only if measured. [Deployment verification](DEPLOYMENT.md#verify-the-deployment)
- [ ] Upload the final video to YouTube as public or unlisted, open the exact link signed out and verify playback and a duration under three minutes. [Official submission rules](https://www.wemakedevs.org/aws/winter/rules)
- [ ] Submit the public repo, video link and short writeup once per team through the organizer’s Winter Hacks form before it closes at midnight IST at the end of 20 December 2026. Save the receipt. [Event page](https://www.wemakedevs.org/aws/winter)

## Interview preparation

- Trace a contested hold through the tenant revision condition, the active-rescue key and the atomic inventory, retry and audit writes. Explain hold expiry and later DynamoDB TTL cleanup.
- Explain how the online ranker and CP-SAT allocator treat eligibility, travel and waiting. Show one losing night from the benchmark.
- Describe how Cognito claims map to role, shelter and tenant. If the cloud deployment is verified, show a scope failure with an isolated account.
- Name the human and AI contributions. Explain one design decision and how the field-test script can check it.
