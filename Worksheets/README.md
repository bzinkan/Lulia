# Worksheets — the generated K-12 worksheet library

This folder holds Lulia's printable worksheet library (lesson / review / quiz per
standard, plus unit tests) and the Python toolchain that generates it. The
production plan and batch status live in `docs/WORKSHEET_PRODUCTION_PLAN.md`.

## Where the content lives (decision 2026-11-06)

| What | Where | Why |
|---|---|---|
| Generators and source: `_tools/*.py`, `_tools/image_manifest.json`, `_tools/generate_images.bat`, `build_index.py`, `sync_worksheets.py`, `INDEX.html`, this README | **git** | Small text, needs history and review |
| Generated output: `elementary/**` (HTML, PDF, DOCX, manifests), `assets/**` (AI-generated scene art), `_tools/demo/`, `_tools/*.html`, `_tools/*.pdf` | **S3 `s3://lulia-worksheets`** (AWS account 135775632425, us-east-1, versioning on, public access blocked, tags `Project=Lulia` / `Environment=dev`) | ~800 MB of binaries that do not diff or delta-compress; git clones stayed at ~8 MB once they left |

Everything under `elementary/`, `grades 5-8/`, `assets/` and the `_tools` demo
artifacts is gitignored (see the Worksheets block at the end of `.gitignore`).
A fresh clone therefore has the tools and `INDEX.html` but no worksheets until
you pull them from S3. `INDEX.html` links will 404 locally until then.

Git LFS was considered and rejected: the library is already ~800 MB, every
regenerated worksheet would add its full size to LFS storage forever, and
GitHub's 10 GiB/month LFS bandwidth allows only about a dozen full clones.

## Sync

Needs the Lulia AWS keys (IAM user `lulia-dev`) in the repo `.env` as
`AWS_ACCESS_KEY_ID` / `AWS_SECRET_ACCESS_KEY` (already there in dev). The helper
reads them itself; no AWS CLI profile is required. It needs `boto3` and
`python-dotenv`, which the api container already has; on the host run
`pip install boto3 python-dotenv` once.

```bash
python Worksheets/sync_worksheets.py status            # what differs, copies nothing
python Worksheets/sync_worksheets.py pull              # S3 -> local (fresh clone, other machine)
python Worksheets/sync_worksheets.py push              # local -> S3 after generating a batch
python Worksheets/sync_worksheets.py push --dry-run    # list what would upload
```

Nothing is ever deleted on either side. Old object versions are kept 90 days,
so a bad push can be rolled back in the S3 console.

AWS CLI equivalents, using the `lulia` profile (set up below):

```bash
aws s3 sync Worksheets/ s3://lulia-worksheets/ --exclude "*__pycache__*" --profile lulia
aws s3 sync s3://lulia-worksheets/ Worksheets/ --profile lulia
```

### The `lulia` AWS CLI profile

Lulia shares AWS account 135775632425 with other products, so **never create
Lulia resources through the default profile** (that is the Gordi deployer).
Lulia is its own project the same way SchoolPilot is: its own profile, `lulia-*`
resource names, and `Project=Lulia` cost-allocation tags.

The `lulia` profile uses a credential process that reads the keys from the repo
`.env`, so the keys exist in exactly one place. On a new Windows machine:

1. Copy `lulia-credential-process.ps1` (lives in `C:\Users\zinka\.aws\` on
   Brian's machine; it is 20 lines that read `.env` and print the AWS credential
   JSON) into your `~/.aws/`.
2. Append to `~/.aws/config`:

   ```ini
   [profile lulia]
   credential_process = powershell.exe -NoLogo -NoProfile -NonInteractive -ExecutionPolicy Bypass -File "C:\Users\<you>\.aws\lulia-credential-process.ps1"
   region = us-east-1
   output = json
   ```

3. Check: `aws sts get-caller-identity --profile lulia` should show `user/lulia-dev`.

On macOS/Linux, `aws configure --profile lulia` with the same keys works too.

## Regenerating content

All commands run from `Worksheets/_tools/` unless noted. Details and the
quality bar are in `docs/WORKSHEET_PRODUCTION_PLAN.md`.

```bash
python wsgen.py --img-art <content modules>   # HTML worksheets (omit --img-art for SVG-only art)
python wsgen_docx.py <content modules>        # editable DOCX twins
python make_pdfs.py                           # HTML -> PDF with local headless Chrome (skips existing)
python generate_images.py --model pro         # scene art via Replicate Flux from image_manifest.json (costs money)
python generate_images_sunburst.py --only a,b # the same art via OpenAI Sunburst, house pictures as style examples (costs money)
cd .. && python build_index.py                # rebuild INDEX.html from the tree
```

After a batch: `python Worksheets/sync_worksheets.py push`, then commit the
changed `_tools/*.py`, `image_manifest.json` and `INDEX.html`.

## Batch sequence for the in-app library

The app serves this library through the Worksheet Library page
(`docs/WORKSHEET_LIBRARY_PLAN.md`). After generating or changing content, run
these in order so the catalog and S3 stay in step (all from the repo root):

```bash
python Worksheets/_tools/split_student.py          # student copies (answer key removed) -> derived/student/
python Worksheets/_tools/make_pdfs.py --student    # student PDFs next to them (local Chrome)
cd Worksheets/_tools && python wsgen.py --emit-json <modules> && cd ../..   # structured source JSON (wsgen batches only)
python Worksheets/_tools/export_catalog_csv.py     # only when Lulia_Content_Catalog.xlsx changed
python Worksheets/build_catalog.py                 # -> data/prebuilt_worksheets/catalog.json
#   from a worktree without the content tree: python Worksheets/build_catalog.py --root C:/GitHub/lulia/Worksheets
python Worksheets/sync_worksheets.py push          # mirror everything incl. derived/ to S3
docker compose exec api python scripts/seed_prebuilt_worksheets.py --dry-run   # validate, then without --dry-run
```

Commit `data/prebuilt_worksheets/catalog.json` and `standards_catalog.csv` with
the generator changes. `derived/` is gitignored like the rest of the output.
The library is behind the `worksheet_library` feature flag:
`docker compose exec api python scripts/migrate_prebuilt_worksheets.py --enable`.

## Repo-size note

Editor tools (Codex) write `refs/codex/turn-diffs/checkpoints/*` refs that
snapshot the working tree, including untracked files. With the worksheet output
untracked but not ignored, one such ref held 748 MB and made `.git` 730 MB. The
ignore rules above stop that from recurring; if `.git` balloons again, run
`git for-each-ref refs/codex/` before suspecting history.
