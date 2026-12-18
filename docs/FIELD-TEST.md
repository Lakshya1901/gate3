# Gate 3 · Volunteer and caretaker usability check

**Status** · Planned. No participant results have been collected.

Use a disposable synthetic tenant with fresh inventory and separate browser sessions. Recruit a small first round of consenting adult outreach volunteers and caretakers, aiming for three per role. Ask volunteers to use a phone and caretakers to use their usual device. Allow about ten minutes per participant. If testing one role at a time, the facilitator operates the other role from a separate session.

## Introduction

> We are testing the app. All shelters and groups in this exercise are fictional. Taking part is optional and you can stop at any time. With your permission, I will note task times, whether you finish, and where you get stuck. Please avoid sharing any names, contact details or real shelter cases. Are you comfortable starting?

Start only after consent. Take coded task notes without names or recordings. Give each person the task and wait for them to choose actions. Record any hint and count that task as assisted.

## Tasks

| Role | Read to the participant | Observe |
| --- | --- | --- |
| Volunteer | “You are at AIIMS Gate 3 with a family of three. One person uses a wheelchair. Find one place for all three and ask the shelter to hold it.” Once the hold appears, ask “What would you do now?” After confirmation appears, ask “What would you use to check in?” | An eligible hold for three, a decision to wait for confirmation and identification of the code when it appears. Time from the end of the first prompt to the visible hold. |
| Caretaker | “A hold request for a family of three has arrived. Accept it. The volunteer now arrives and gives you this code. Check in the group and tell me where you can see that it worked.” | Confirmation on the intended row, successful code redemption and visible receipt. Record time from prompt to confirmation and from sharing the code to the receipt. Give only the newly issued test code. |
| Volunteer recovery | “The first shelter has declined the hold. Try to find another suitable shelter for the same group.” | Correct reading of the declined status and another eligible result with the same group details. Time from the end of the prompt to the alternate result. Fixture check before each session so the selected shelter can decline and another suitable shelter remains. |

After each task, ask what they expected to happen next. Reset the first scenario for the recovery task. Confirm the backend in the success scenario reserves three places once and moves those same three from held to occupied on check-in.

## Measures

Log role, device category, scenario, elapsed seconds, unassisted/assisted/failed, wrong destination or premature-departure interpretation, and any observed obstacle. After two minutes, offer a standard hint or move on and retain the recorded outcome. Target at least two of three participants per role completing the primary task unassisted within 90 seconds, plus zero premature-departure interpretations. Treat these thresholds as usability targets for this round. Report counts with their denominators, median completion times among unassisted successes, and observed errors. Keep field results separate from the synthetic allocation benchmark and local API timing.
