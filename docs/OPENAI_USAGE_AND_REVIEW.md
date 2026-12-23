# OpenAI model routing, usage and teaching review

## Choose the model by role

The shared Messages client uses OpenAI Responses with response storage disabled. Existing bare Claude model names in saved work map to the OpenAI fast or routine tier. The client rejects explicit cross-provider routes and Anthropic keys. Old provider variables do not select a different provider. A stored legacy parameter can remain in AWS Systems Manager without being passed to the task. New API tasks exclude the old credential. During the [two releases](AWS_DEPLOYMENT_PLAN.md#two-releases-for-the-nationwide-launch), the ECS execution role keeps startup access for the old rollback revision only. Retire that access when the old definition is no longer needed.

The [role settings](../src/lms_agents/tools/model_roles.py) are server-side controls. A work order cannot select a more expensive role. These are provisional operating choices. No model here has passed an independent educator validation solely by being listed.

| Work | Default | Setting |
| --- | --- | --- |
| Intent and fast extraction | GPT-6 Luna | `OPENAI_INTENT_MODEL` and `OPENAI_EXTRACTION_MODEL`, otherwise the fast tier |
| Lesson and unit plans, Week Plan, planning briefs, curriculum sequencing and plan revisions | GPT-6.3 Astra | `OPENAI_PLANNING_MODEL`. Curriculum sequencing follows this setting unless `OPENAI_CURRICULUM_MODEL` is set. |
| Worksheet guidance, worksheets, questions, accommodations, interactive material and edits | GPT-6.2 Astra | `OPENAI_WRITER_MODEL` with optional task overrides |
| Advanced visual planning, diagram placement and image descriptions | GPT-6.3 Astra | OPENAI_VISUAL_PLANNING_MODEL |
| Rubrics and instructional revisions | GPT-6.2 Astra | OPENAI_RUBRIC_MODEL and OPENAI_REFINE_MODEL |
| Independent review of worksheets, keys, new activity drafts, generated Google content and library illustrations | GPT-6.2 Sol | OPENAI_QA_MODEL |
| Generated teaching illustrations and edits | GPT Image 2.6 Sunburst | Shared IMAGE constant |
| OCR and comparison baseline | GPT-6.1 Terra | OPENAI_OCR_MODEL and OPENAI_MAIN_MODEL |

These are the owner's selections for development. The historical trial measured a smaller sample. Preserve its results as recorded. No route should automatically spend grant funds to test access or silently substitute a reviewer on failure.

The fast tier uses `OPENAI_FAST_MODEL`. The routine tier reads `OPENAI_ROUTINE_MODEL` or `OPENAI_MAIN_MODEL`. Planning and visual planning each default to the advanced tier when their own settings are absent. The checker has its own default even when `OPENAI_COMPLEX_MODEL` changes. The shared role resolver requires known prices and rejects a reviewer that matches a production writer, repair, planning or rubric model, including dated aliases. If an author role moves to Sol, configure a different qualified checker before rollout. A separate model can still make the same mistake. Retain deterministic checks, render review and teacher approval. Existing specialized services such as embeddings and video processing have their own provider configuration.

## Read the owner cost page

The existing [admin cost endpoint](../src/lms_agents/routers/admin.py) requires an authenticated owner session. Its [dashboard](../dashboard/src/app/admin/costs/page.jsx) uses the database calendar month. Apply Alembic revision `0084_openai_usage` before deploying the updated meter. The revision adds counts and status fields to `llm_usage`. The usage meter does not store prompts, images or model answers.

- The OpenAI estimate starts from `OPENAI_ALLOWANCE_USD`, default $500, and subtracts known recorded GPT model charges. Check actual account balance, eligible usage, expiry and reset date with the provider. This setting does not limit spending. The isolated comparison ledger has a separate limit.
- A reconciled charge takes precedence over a token estimate. Missing prices, failed provider calls without counts and ambiguous image token splits remain unmeasured. A missing OpenAI charge suppresses the remaining estimate. An empty or partial ledger can also result from disabled recording, database errors, older installations, separate scripts or other applications using the same account.
- The charge per exported or sent resource divides this month's assignment-linked OpenAI charges, including unused drafts, by the number of distinct complete assignments in that group with an export or send event this month. Sending or exporting one resource multiple times counts once. This is a proxy for use. It cannot establish correctness, classroom use or educator approval.
- Verification, rejection, retries and image totals can overlap. Image attempts preserve generation versus editing and the result of a visual check where a workflow makes one. A completed request can still require teacher review. The retry counter covers explicit retries recorded by the application. A transport retry hidden inside a provider SDK may be absent.
- Keep `LLM_USAGE_RECORD` enabled for normal operation. Historical records predate the new operation, review and reasoning fields. The migration cannot reconstruct those details.

The [rate table](../src/lms_agents/config/pricing.py) and [usage meter](../src/lms_agents/tools/llm_usage.py) use standard list prices. Verify [OpenAI pricing](https://developers.openai.com/api/docs/pricing) before changing a role or promoting a new model. Count cached reads and cache writes separately from fresh input. Twelve-hour writes are a subset of writes. Reasoning tokens already count toward output. For GPT-6 requests above 272,000 input tokens, the higher rates apply to the whole request. The [Sunburst meter](../src/lms_agents/tools/image_usage.py) separates image and text inputs and records generated image output. Account-specific discounts, external charges and specialized service tiers can differ from estimates.

## Review an original teaching example

The [case library](../src/lms_agents/config/teaching_cases.py) includes a task, success criteria, a plausible weak response and a corrective teaching move for each of 12 disciplines across four grade bands. Every case begins as a draft. These examples use original content, with simulated sources identified in the activity. No teacher archive, student submission or production feedback is copied into the library. The review process does not train model weights.

Inspect one candidate offline from the repository root.

```sh
python -B -m src.lms_agents.tools.teaching_examples --coverage
python -B -m src.lms_agents.tools.teaching_examples math g68
```

1. A subject-qualified human reviewer should independently solve the task or rehearse the activity. Check the grade band, course, target vocabulary, accessible alternatives, topic match and each listed output format. Verify claims, units, source labels, accepted alternatives and every answer. Check that the weak response is plausible and that the follow-up targets the actual misconception.
2. If anything fails, revise the case and regenerate its packet. Keep the example out of live prompts until the revised version passes human review.
3. Record an affirmative human decision by reviewed source change to `_HUMAN_REVIEWS` in [teaching_examples.py](../src/lms_agents/tools/teaching_examples.py). Use the packet ID and a `Review` containing a true boolean, a non-sensitive reviewer identifier, the review date, the exact packet SHA-256 digest and a short rationale. Keep student information out of review notes. Remove the entry to withdraw approval.
4. Run the [offline tests](../tests/test_teaching_examples.py) and recheck the packet. A change to the case, grading criteria, scope, anchor or method invalidates the old digest. Updating the digest requires a fresh human review.

The pedagogy director keeps the generic teaching method, visual guidance and checks. It removes the raw example from the shared prompt. A reviewed case requires a recognized grade, matching discipline and format, and a matching topic phrase. The Spanish examples require a Spanish course or subject. Teacher exemplars take precedence, and isolated reader and browser requests skip this library. The weak response and reviewer details stay out of model requests.

## Class preferences

Teachers can save or clear four choices in **Next Week → What Lulia learned**. Lulia saves only the selected identifiers with the class. New plans carry a snapshot of those choices. New practice can use them where the format permits. A specific instruction such as “questions only” or “no worked examples” overrides a saved choice for the request. A cleared preference leaves already built materials unchanged. These settings are separate from candidate reviews, source uploads and billing.
