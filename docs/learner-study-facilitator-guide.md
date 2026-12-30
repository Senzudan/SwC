# SwC learner study — facilitator guide

**For the adult-supervised study team. Do not hand this entire guide or answer materials to participants.**  
This is a protocol aid, not ethics approval. Follow the approved study plan and local requirements.

## Before the first session

- Obtain the responsible adult supervisor's approval and any applicable ethics approval.
- Confirm all participants are adults (18+), can consent and satisfy the criteria in learner-study-plan.md. Do not recruit minors.
- Verify the deployed preview and record the exact Git commit, browser version, viewport and date in the facilitator's environment log. Do not record participant identity.
- Run the current repository tests for the prepared Impact examples. Do not run sessions if prepared labels or the browser runtime are failing.
- Prepare a plain code/diff packet from web/examples/cart_pricing/old and new, plus the declared inputs in cart_pricing/meta.json. Do not include meta.json, claims, report output or answer labels in the participant packet.
- Prepare the delayed date_formatting packet separately from web/examples/date_formatting/old and new, plus its declared inputs. Keep it closed until Session B.
- Do not ask participants to sign in, submit a repository, paste personal code or provide contact details.
- Use a printed or local copy of the blank CSV template in an approved, access-controlled location. Do not store filled rows in GitHub.

## Consent and eligibility script

Read this before any task:

> We are evaluating whether this software and its explanations are understandable. We are evaluating the product, not you. Some tasks ask you to predict what a small Python project will do. There are no penalties for an incorrect answer, and you may ask to stop, skip a question or take a break at any time.
>
> The examples are synthetic. The tool separates possible code connections from behavior observed on a finite set of prepared inputs. A result does not prove that a program is safe or that all behavior has been tested.
>
> We will record only an anonymous study code, task answers, broad Python experience band, time taken and requests for help. We will not record your name, contact details, screen, voice or personal code. The coded notes will be stored in the location approved by the study supervisor and will not be uploaded to this repository. They will be deleted according to the approved retention rule.
>
> Your participation is voluntary. You may stop at any time. If you want your coded row removed before the analysis is aggregated, use the study code on your copy of this information to tell the study supervisor. Once anonymous results have been combined, it may not be possible to identify and remove an individual contribution.
>
> Do you understand the information and agree to take part? Are you at least 18 years old?

Record only consent confirmed yes/no and adult eligible yes/no. If either answer is no, do not start the tasks and do not create a participant row. Do not ask for a birth date or proof of identity in the research worksheet.

## Neutral facilitator rules

- Read task prompts verbatim. Do not explain a code term unless the prompt permits a clarification.
- If a participant asks for help, repeat the task instruction once, record a help request and do not reveal an answer.
- Do not praise a correct guess more than an incorrect one. Say: “Thank you; please explain how you reached that answer.”
- Capture predictions before revealing results.
- Do not rush a participant or suggest that faster is automatically better.
- Stop if the website, browser, runtime or task data fail. Mark that task invalid_environment, not wrong.
- Do not ask why someone is “bad” or “good” at coding. Ask which information was missing.

## Session A run sheet

### A1. Baseline — cart pricing, no SwC

Read:

> This is a small fictional Python project. The earlier and updated versions are shown in the packet. A discount rule was edited. Two example carts are supplied. Without running the project, mark each file that you expect to show different recorded behavior for at least one of these carts. You may also mark files where you cannot tell. For each selection, give one sentence explaining why.

Ask the participant to predict the affected file set and explain their reasoning. Do not show analysis output. Record time and help requests.

### A2. Guided challenge

Open /workspace.html. Read:

> The two code panels show an earlier and an updated version. For each card, choose whether you expect the result to stay the same or change. Then the tool runs both versions on its prepared input and shows what it observed. You do not need to type code.

Let the participant proceed. Do not explain Python semantics or tell them which button is correct. Record challenge score and duration as usability measures only.

### A3. SwC-assisted — cart pricing

Open Case Library → Cart pricing, or navigate directly to:

/workspace.html?project=cart_pricing#view-impact

Before running, read:

> Now use the Whole project view. Before you run it, predict which files will show a difference on the prepared inputs. The labels on this page describe different kinds of evidence; read them, then make your prediction. Tell me what you expect and why.

Capture predicted changed files before clicking Run. After the run, ask:

1. badge.py is shown as LINKED in the static view and SAME in the observed view. What do you think those two labels are saying?
2. formatting.py is shown as NO CALL PATH but CHANGED in the observed view. Does “no call path” mean the file cannot be affected? Why or why not?
3. What would you need to know before claiming that a SAME result applies to inputs other than the prepared ones?

Do not offer the answer until all responses are recorded.

### A4. Boundary probes

Ask without showing another result first:

- “What would UNKNOWN tell you about a relationship that the static analyser could not resolve?”
- “What does NOT EXERCISED tell you? What does it not tell you?”
- “What is the difference between NOT TESTED and NO DIFFERENCE FOUND?”
- “Would you call this change safe based only on this report? What additional checks would you want?”

Record the misconception in neutral language. Avoid recording names or identifiable quotations.

## Session B — delayed transfer, 5–7 days later

Before opening the case, ask:

> Since the last session, have you seen the SwC Date formatting example, read its source or looked at its analysis output?

Record prior_exposure yes/no/unsure. If yes or unsure, mark the task exposed and do not score it as unseen transfer.

If no, read:

> This is a different fictional Python project. The date-formatting rule has changed. Two reminders are provided: one uses the short format and one uses the long format. Without opening SwC or running the project, predict which files may behave differently on these inputs, which may not be exercised, and what you cannot tell from the code alone. Explain what evidence would change your mind.

Capture prediction and explanation before revealing anything. Record time and help requests. The facilitator can then show the Date formatting result for debrief.

## Answer contract and facilitator-only checks

Do not include answer labels in participant packets. The repository's source of truth is:
- Case descriptions, source files, inputs and claims: web/examples/cart_pricing/meta.json and web/examples/date_formatting/meta.json.
- Computed static and observed behavior: tests/test_impact_analysis.py, especially the assertions for badge.py, formatting.py, dynamic dispatch and unexercised files.
- Before each study wave, run the project tests and confirm metadata and engine agree. If they disagree, stop and resolve the fixture/test issue before administering the task.

Expected teaching contrasts for cart pricing:
- badge.py: reachable through a static path; both prepared runs recorded matching events. This does not establish equivalence for all inputs.
- formatting.py: the static call resolver finds no path; one prepared input still records a runtime difference. A missing resolved path is not a no-impact proof.

Expected transfer themes for date formatting:
- Dynamic dispatch leaves unresolved static relationships; UNKNOWN is not NO CALL PATH and not “unaffected”.
- Some files receive no recorded calls for the supplied inputs; NOT EXERCISED is not an observed SAME.
- The prepared inputs are finite and cannot prove that all other inputs behave the same.

## Close-out and data handling

- Thank the participant; do not label their performance.
- Check no identifying information, private source code or contact details entered the worksheet.
- Transfer the coded row to the approved restricted study location. Never add it to a pull request, GitHub issue or public repository.
- Provide the participant with their code and approved withdrawal instructions.
- Delete temporary task notes according to the retention rule approved before recruitment.
