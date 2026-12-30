# Beginner learning study: SwC

**Protocol status:** draft ready for adult-supervisor review; no participant sessions have been run.  
**Version:** 1.0  
**Design:** small formative, repeated-task pilot; target 6–8 adult volunteers.

## 1. Research question

Does using SwC help a beginner Python learner make and explain better predictions about the effects of a code change across multiple files, and can the learner apply the same reasoning to a different project later?

This is a formative usability and learning study, not a statistically powered efficacy trial. The eight-card challenge score is not, by itself, evidence of understanding, transfer or retention.

## 2. Governance and participant protection

- Recruit **adults aged 18 or older only**. This protocol is not for minors.
- A responsible adult supervisor must review and oversee recruitment, consent, data handling and sessions. Obtain any school, university, employer or other applicable ethics approval before recruitment. This document is a working protocol, not ethics approval or legal advice.
- Participation is optional. There is no effect on grades, employment, access to services or project participation.
- Do not recruit someone who may feel pressured by the facilitator. Avoid a teacher, manager or evaluator recruiting someone over whom they have authority.
- Participants may stop at any time, skip a question or request a break. Do not argue with or penalize someone for stopping.
- Use only the synthetic examples bundled with SwC. Do not ask for personal, employer, school or third-party source code.
- Do not make audio/video or screen recordings. Do not collect names, email addresses, phone numbers, exact birth dates, school/employer names, account IDs, IP addresses or free-form biographical details.
- Use a random participant code. Keep no identity-to-code key. Store coded worksheets only in a location approved by the responsible supervisor, with access limited to the study team.
- Do not put participant-level data in GitHub, public issue comments, analytics, Cloudflare logs or this repository.
- A participant may request deletion of their coded row before analysis is aggregated by providing their code. Explain that deletion may no longer be possible after anonymous results have been combined.
- Proposed retention: delete row-level notes and worksheets 90 days after the final summary, unless the approved supervisory policy requires a shorter period. Record the actual retention decision before recruitment.

**Go/no-go rule:** no recruitment or data collection until the adult supervisor has approved this protocol, the consent script, the storage location and any applicable ethics requirements.

## 3. Participant criteria

Target 6–8 volunteers who:
- are 18 or older and can provide informed consent;
- have written and called basic Python functions and used imports;
- can read a small Python project with several files;
- have limited experience tracing the effects of a change across multiple files.

Do not require a particular course, institution, employer or qualification. Do not collect exact age or institution. Record only a broad experience band (new to multi-file code, some multi-file experience, frequent multi-file experience) and whether the participant has previously used SwC or seen the specific examples.

If a person has already seen a case, record that exposure and do not treat that task as an unseen transfer result.

## 4. Study design and session sequence

Use the same instructions and order for every participant. Target 30–40 minutes for the first session and 15 minutes for a delayed follow-up 5–7 days later. These are planning targets, not performance requirements. Do not coach correctness.

### Session A — baseline, guided use and explanation

1. **Consent and eligibility (3–5 min).** Read the consent script in the facilitator guide. Confirm the participant is an adult, understands the task and agrees. Assign a random code.
2. **Baseline prediction (5–7 min).** Give the participant the cart-pricing before/after code packet as a plain diff/file packet, without opening SwC or showing analysis results. Ask which files they expect to behave differently on the supplied inputs, and why. Capture the answer before SwC use.
3. **Guided challenge (5–8 min).** Open the SwC workspace and ask the participant to complete the eight-change challenge without coaching. Record duration, answer score and help requests separately. Do not describe the score as a learning result.
4. **SwC-assisted multi-file task (8–10 min).** Open the prepared cart-pricing project. Before running it, ask which files will show a runtime difference. Capture the prediction and rationale before revealing the result.
5. **Explanation probes (5–8 min).** Ask why badge.py is LINKED but observed SAME; why formatting.py has NO CALL PATH but is observed CHANGED; what UNKNOWN means for dynamic calls; what NOT EXERCISED means; and why NO DIFFERENCE FOUND on finite inputs does not prove equivalence or safety.
6. **Neutral debrief (2 min).** Ask what was confusing, what information was missing and what they would do next before trusting a change. Do not correct answers until all responses are recorded.

### Session B — delayed transfer (5–7 days later)

1. Ask whether the participant has seen the Date formatting example or inspected its source/results since Session A. Record prior exposure.
2. Before showing SwC or its analysis, give the participant the date-formatting task packet and supplied inputs. Ask them to predict which files may differ, which may be untested and what cannot be determined from source alone.
3. Ask them to explain where dynamic dispatch may limit static call-path analysis and what a missing runtime event does or does not establish.
4. Do not open the SwC result until the prediction and explanation are captured. Then optionally show the prepared result for debrief.
5. If the participant already knows the case, mark the task exposed and do not score it as unseen transfer. Do not substitute a different task mid-session.

The participant packets are administered from the public prepared examples, but participants should not browse repository metadata or test answer files. Public source visibility means this is not a sealed assessment; prior exposure must be recorded.

## 5. Tasks and evidence

The exact prompts and facilitator sequence are in the facilitator guide. Use these prepared projects:

- **Baseline and assisted task:** cart_pricing. Its contrast includes a linked file that was exercised but had matching recorded behavior, and a file with no resolved call path that nevertheless had a recorded difference on a prepared input.
- **Delayed transfer:** date_formatting. It includes dynamic-dispatch uncertainty, a file with no resolved path that was observed to change, and files not exercised by the supplied inputs.

These are synthetic teaching projects, not production repositories or ground truth for all possible behavior. Use the project meta files and tests/test_impact_analysis.py as the answer contract. Check the tests before each study wave so the answer contract has not drifted.

## 6. Measures — keep them separate

Record one row per participant and task using learner-study-data-template.csv. Use learner-study-rubric.md.

1. **Prediction accuracy:** file-level true positives, false positives and false negatives for predicted observed changes. Keep NOT EXERCISED separate from SAME; it is not a negative observation. Report precision/recall only where denominators are defined, alongside raw counts.
2. **Explanation quality:** score each concept from 0–2. A correct guess without a defensible explanation is not a correct explanation.
3. **Task completion:** duration in seconds and number of neutral clarification/help requests. Do not treat faster as automatically better.
4. **Concept interpretation:** separately note confusion about LINKED, NO CALL PATH, UNKNOWN, SAME, NOT EXERCISED and NOT TESTED.
5. **Delayed transfer:** score the unseen date-formatting task separately. Do not combine it with challenge score or assisted cart task.

Do not calculate or report statistical significance from 6–8 participants. Summarize individual patterns, counts and ranges. Preserve negative, mixed and null findings.

## 7. Analysis and decision rules

- Build a participant-by-task table with anonymous codes only.
- Report the denominator for every accuracy figure and distinguish missing, skipped and exposed tasks.
- Summarize the most frequent wrong explanations, not only wrong file predictions.
- Compare baseline and SwC-assisted performance descriptively; this small, unrandomized design cannot support causal attribution to SwC.
- Review delayed-transfer results separately. An exposed transfer task is not evidence of transfer.
- Change examples only when a concrete observed confusion point supports the change.
- Do not claim that SwC improves learning, review quality, defect detection, safety or productivity from this pilot.

**Stop and report a limitation** if the browser/runtime fails, the environment differs from the documented version, expected labels fail repository tests, or a participant cannot access the material. Do not score a broken or incomplete run as a participant error.

## 8. Study pack

- learner-study-facilitator-guide.md — consent script, exact prompts and run sheet.
- learner-study-rubric.md — reproducible scoring anchors.
- learner-study-data-template.csv — empty, non-identifying data template. Never commit completed participant rows.
- learner-study-plan.md — protocol and governance.

## 9. Current status

Protocol and instruments are prepared for supervisor review. No participants have been recruited, no sessions have been conducted and no results exist. Issue #13 remains open until the adult-supervised pilot is run, analyzed and reported honestly.
