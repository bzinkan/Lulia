# The name reader (Phase 189)

A paper printed without a Lulia code does not say whose it is. With the name reader on, Lulia reads the
name written on the paper and pairs it with the class list, so the teacher only checks it.

The reader is **off** until the three steps below are done, in this order. With it off, everything works
as before: the teacher says whose each paper is from a picture of the name.

**In production the reader has been on since 2026-12-08.** All three steps were done that day: account
135775632425 became the management account of a new AWS organization (it was in none), the
`lulia-ai-opt-out` policy was attached to it, the boundary was applied, and Terraform and a Deploy turned
the switch on. A one-off task with the API's own role then sent one made-up name picture ("Name: Robin
Sample", drawn by code) through `name_reader.read` on the live image, and every word came back. Real
handwriting on a real scan has still not been tried.

## What is read, and by whom

- Only the small picture of the Name line on a copy's first page (`plain_pages.name_picture`, the same
  picture the teacher is shown). Never a page, an answer or anything else on the paper.
- Only by Amazon Textract (`DetectDocumentText`), inside Lulia's own AWS account, where the scans are
  already stored. OpenAI, Anthropic and Google never see the picture or the name: every page a model
  sees still has its names painted white first (decision 10).
- What Textract reads is used once, in memory, to find the student. It is not stored and not logged. A
  failure is logged by its error code only.
- Code decides whose the paper is (`name_reader.match`), and only when exactly one of the teacher's
  students fits what was written. Anything less is a question for the teacher, as before.
- A paper named this way is a draft like any other (decision 40). Results and the paper's page show the
  picture of the name beside the student, with "Not right? Change it".

One call a paper with no code, about $0.0015 each: a class set of 30 costs about 5 cents.

## Turning it on

### 1. Tell Amazon not to keep what its reader is sent (Brian, once)

By default AWS may store what is sent to Textract and use it to improve its services. An **AI services
opt-out policy** stops that. It is set in AWS Organizations, from the organization's management account,
with a login that can change the organization (not `lulia-dev`). If account 135775632425 is not in an
organization yet, create one from it first: it is free, and opt-out policies exist only there.

The short way is one script, run with that login. It does the steps below, says in one plain line why it
stopped if it stops, and is safe to run twice:

```
infra\bootstrap\ai_opt_out.ps1
```

If it says the account is in no organization yet, run it again with `-CreateOrganization`. It ends with
"Done." only when AWS itself reports Textract as opted out for the account.

By hand, in the console: AWS Organizations → Policies → AI services opt-out policies → Enable, then create a
policy with the content below and attach it to account 135775632425 (or to the root).

```json
{
  "services": {
    "textract": {
      "opt_out_policy": { "@@assign": "optOut" }
    }
  }
}
```

That opts out of Textract only. Replacing `"textract"` with `"default"` opts the account out of every AWS
AI service. Either one changes only what AWS keeps; nothing stops working. The account is shared with
SchoolPilot and Gordi, so the wider choice is Brian's.

The same with the CLI, from the management account:

```
aws organizations enable-policy-type --root-id <r-xxxx> --policy-type AISERVICES_OPT_OUT_POLICY
aws organizations create-policy --name lulia-ai-opt-out --type AISERVICES_OPT_OUT_POLICY --description "AWS keeps nothing sent to Textract" --content file://ai-opt-out.json
aws organizations attach-policy --policy-id <p-xxxx> --target-id 135775632425
aws organizations describe-effective-policy --policy-type AISERVICES_OPT_OUT_POLICY --target-id 135775632425
```

The last command must show `optOut` for `textract` before step 3.

### 2. Let the API call the reader (Brian, once)

`infra/bootstrap/lulia-permissions-boundary.json` now allows `textract:DetectDocumentText`. Apply it the
way every boundary change is applied:

```
infra\bootstrap\grant_access.ps1
```

Nothing uses the permission until step 3: Terraform gives it to the API's role only while the reader is on.

### 3. Turn the reader on

In `infra/terraform/terraform.tfvars`:

```
name_reader                    = true
name_reader_ai_opt_out_applied = true   # step 1 is done
```

Then plan and apply through `infra/scripts/tf.ps1`, and press Deploy. Terraform refuses the first line
without the second, and the API refuses to start in production with `NAME_READER=textract` and
`NAME_READER_AI_OPT_OUT` not true (`tools/runtime_config.py`).

What the plan should show, and nothing else: the API's role gains `ReadNamesOnPapers`
(`textract:DetectDocumentText`), and the `api` and `migrate` task definitions are replaced. A plan always
shows those two as replaced, because every release registers its own revision outside Terraform, so read
the settings instead of the diff: against the live revision (`aws ecs describe-task-definition`) the only
new ones are `NAME_READER=textract` and `NAME_READER_AI_OPT_OUT=true`. The image reads `bootstrap` until
Deploy, which is why Deploy comes straight after the apply: the running service keeps its old revision
until then.

To turn it off again, set `name_reader = false`, plan, apply and Deploy. Papers already named stay named.

## Checking it

Scan a few copies printed without codes, with names from the class list written on them. After grading,
each paper on Results should show its student, the picture of the name and "Lulia read this name on the
paper. Check it against the picture." A name two students share, a name nobody has, or a near spelling
should come back as "Whose paper is this?".

If every paper comes back unnamed, look in the API log for `[name_reader] the name reader could not be
used (AccessDeniedException)`: step 2 or the Terraform apply is missing. After a failure the reader rests
for five minutes, so a stack is never held up by it.

## A local try

Set `NAME_READER=textract` in `.env`. The `lulia-dev` keys there need `textract:DetectDocumentText` too,
which is Brian's to add. Use made-up names only: a local run is not covered by the production guard.

## What was and was not measured

Measured with stand-ins for Textract's answer: the matching rules (`tests/test_name_reader.py`) and the
whole path from a scanned stack to named papers (`tests/test_plain_pages.py`). On a real scanned class
set the name pictures were 8 to 15 KB each, well inside Textract's limits.

Not measured yet: how well Textract reads real children's handwriting on a real copier's scan. The rules
are strict on purpose (a name part alone must be read with 90% confidence or more), so a hard-to-read name
is asked about, not guessed. The first real stacks will show how many papers that is.
