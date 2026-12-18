# Gate 3 design critique

Method: dual-agent review with independent design and detector assessments.
The baseline was the original Phase 1 production build at `/volunteer` and
`/shelter`, at desktop and 390 × 844 phone sizes. The design review used
intercepted browser responses for uncommon states to avoid changing demo inventory.

## Baseline design health 23/40

| Usability heuristic | Score | Repair that earns the next point |
| --- | ---: | --- |
| Visible system status | 2 | Separate meaningful announcements from the ticking clock and explain when to wait. |
| Match the real world | 2 | Replace intake jargon and explain single-site placement. |
| User control | 2 | Put recovery beside expired, declined and unmatched requests. |
| Consistency | 3 | Emphasize the recommended request after search and use full-size targets. |
| Error prevention | 2 | Confirm declines inline and normalize pasted codes before validation. |
| Recognition | 3 | Show destination, stock and freshness where the choice is made. |
| Efficiency | 2 | Put phone check-in first and support direct group-size entry. |
| Visual hierarchy | 3 | Move historical evidence out of the task flow and simplify repeated ranking copy. |
| Error recovery | 2 | Place code errors by the field. Offer direct search recovery. |
| Help and documentation | 2 | Label the simulation at entry and explain the next action for each state. |

## Findings and fixes

| Priority | Observed issue | Design response |
| --- | --- | --- |
| P1 | At 390 px, historical evidence took 185 px above the task. The first search button began at y=767. | Give the dated evidence its own home view and clear entry points. Start the volunteer screen with the task. |
| P1 | After search, the amber search button competed with two equally styled hold buttons. | Make the best match the primary request. Recede search, and include the destination in each request's accessible name. |
| P1 | The phone check-in field started at y=738 with an empty queue and y=1051 with three holds. | Place check-in before the queue in visual and keyboard order. Keep inventory actions in a disclosure. |
| P1 | The wrong-code alert rendered above the viewport after submission. | Show the error beside the field and retain the submitted code for correction. |
| P1 | The requested hold left the next physical action implicit. | State that volunteers should wait for caretaker confirmation. Surface arrival instructions and the code together after confirmation. |
| P1 | Confirm and decline were adjacent one-tap actions. | Keep confirmation immediate. Ask for inline confirmation of decline with the group alias and place count. |
| P2 | Expired, declined and unmatched results directed users back through the form. | Put refresh, edit or alternate-shelter actions at the point of recovery. |
| P2 | Intake terminology required interpretation. The stay-together toggle implied split placement. | Ask who needs shelter, and explain the single-site behavior when the requirement is relaxed. |
| P2 | Results repeated the same policy copy. The initial list looked filtered. | Keep scoring reasons in the ranking disclosure and label the initial inventory as unfiltered. |
| P2 | Pasting a hyphenated code lost the sixth character. | Strip separators before applying the six-character limit. |
| P2 | Countdown ticks and state changes shared a live region. Queue updates were silent. | Announce hold status and queue counts separately from visual countdowns. |
| P2 | The group stepper took 22 taps to reach 25. Some targets were 35–38 px high. | Add direct number entry and 44 px minimum targets for search, hold and access controls. |
| P2 | The Local demo label disappeared on phones. | Keep the environment marker visible next to the identity and dataset labels. |

The strongest elements were the privacy promise beside the form, the separation of
historical evidence and synthetic data, and the prominence of the confirmed code.
They remain part of the revised design.

At 390 × 844, the revised volunteer search starts at y=616, 151 px higher than
the baseline. The caretaker code field starts at y=449, 289 px higher than the
empty-queue baseline. Browser checks also confirmed that the wrong-code error
stays in view and pasted codes retain all six characters.

## Detector evidence

The source scan returned zero findings. The overlay grouped the original mobile
volunteer screen into six warnings and four advisories, desktop volunteer into
five warnings and four advisories, and both caretaker sizes into five warnings
each. Both browser sizes had visible keyboard focus and no horizontal overflow.
The desktop chip rule referred to an unboxed location label, so it was treated
as visual hierarchy evidence rather than a literal chip defect. Small secondary
text and oversized negative heading tracking were corroborated directly.

Both browser assessments used separate contexts. The detector overlay ran in
four contexts and its local server was stopped after capture. No critique ignore
list applied. The original screens were the scored baseline. The fixes were
verified separately with browser and API checks.
