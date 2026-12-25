# History rewrite of the development branch (2026-12-14)

## What happened

On 2026-12-14 the branch `upgrade/evidence-quality-2026-12` was pushed to GitHub for the first
time. It contained the raw questions, reference answers and labels of two held-out test sets:

| Removed from every commit of the branch | Content |
|---|---|
| `evaluation/datasets/groundedai-regdocs-test-v2/questions.jsonl` | 60 test questions with answers and evidence quotes |
| `evaluation/datasets/groundedai-regdocs-test-v2/editions.jsonl` | 6 labelled edition changes |
| `evaluation/datasets/groundedai-mdr-test-v1/questions.jsonl` | 37 test questions with answers and evidence quotes |

Two reports also carried the per-question records of those runs (questions' answers, quotes and
claims). Their `per_question` lists were removed from every commit; the aggregate results, the
settings and the environment fields are unchanged, and a `per_question_removed` field says so:

* `evaluation/reports/evidence-quality-2026-12/regdocs-test-v2.json` (60 records removed)
* `evaluation/reports/hardening-2026-12/mdr-test-v1-final.json` (37 records removed)

On 2026-12-25, before DocStress was merged into `main`, the remaining files of both retired sets
(their READMEs, manifests and `SPEC.md`, and the aggregate reports `regdocs-test-v2.json`,
`editions-test-v2.json` and `mdr-test-v1-final.json`) were removed from the working tree: no
current code or test needs them. They stay unchanged in the tag `groundedai-dev-final`; the
per-question records were not restored, and the sets are not run again.

The material was public for about 30 minutes (GitHub activity log: branch created 17:25:55 UTC,
history replaced 17:55:31 UTC). It is evaluation material, not credentials or personal data. No
other branch, tag or release contained it, and `main` was never changed. No pull request had been
opened from the branch.

## What was done

* A complete copy of the material and a Git bundle of every ref were kept outside the repository
  before anything was changed.
* The 67 commits of the branch that are not on `main` were rewritten with `git filter-repo`
  (`--refs ^7aa1e8a upgrade/evidence-quality-2026-12`, a file-info callback that dropped the
  three files and emptied the two `per_question` lists). Commits on `main` were not touched; the
  branch still starts from `main` at `7aa1e8a`. 65 commits got new IDs; the two
  oldest did not contain the files and kept theirs.
* Checks on the rewritten branch: none of the three files is in any commit; no `per_question`
  list is in either report in any commit; a search for the text of all 97 questions finds nothing
  in any commit or commit message. The code, documents, aggregate reports and gates are otherwise
  identical to the old tip (new tip `c10ddc4`).
* The branch was replaced with `git push --force-with-lease`.
* Commit IDs quoted in the documents, gates and reports were changed to the ID of the same commit
  in the new history (2026-12-15). Nothing else in those records was changed. The table of old and
  new IDs is kept outside the repository, because old IDs lead to the removed material.

## What this cannot undo

* GitHub may keep the old commits reachable by their full ID until its garbage collection runs or
  GitHub support removes them; old IDs can still open on github.com in the meantime.
* Anyone who fetched or cloned the branch during those 30 minutes, or any cache of it, still has
  the material.

For this reason both sets are **retired**: `groundedai-regdocs-test-v2` and
`groundedai-mdr-test-v1` are permanently unsuitable for independent validation and are not run
again for a release. Their recorded results stay as historical evidence only. The next held-out
test (`evaluation/PREREGISTRATION_V3.md`) uses new documents, and its questions stay out of the
public repository until after its single run.
