# Release readiness (2026-12-07)

Assessment of the branch `upgrade/hardening-2026-12` after the hardening round. The figures come
from the reports and test runs named below; [KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md) has the
detail.

## Verdict

**Not production-ready** for confidential or regulated documents in a shared deployment, and
not ready to be presented as a compliance or decision tool.

**Ready for:**

* demonstrations on public documents (the browser demo, or the cloud API with public files);
* a local installation used by one person or one team on their own machine;
* technical evaluation by engineering teams, with the reports and datasets in this repository.

Two things decide this. Answer quality on unseen regulatory text is low: 14 of 33 answerable
held-out MDR questions were answered correctly, and 14 were refused. And a shared deployment
lacks user accounts, permissions, audit logging and encryption at rest.

## Requirements

| Area | Status | Evidence |
|---|---|---|
| Every quote is real and on the page given | Met | 100% verbatim and on the stated page on every development, validation and test set (`evaluation/reports/hardening-2026-12/`) |
| Unanswerable questions are refused | Met on the MDR sets; partly on NIST | MDR test 4 of 4, MDR development 4 of 4; NIST test 4 of 6 |
| Answerable questions are answered | **Not met** | MDR test (held out): 14 of 33 correct, 14 false refusals, 5 wrong answers with real quotes |
| Version changes are reported | Partly | 16 of 18 between fictional editions; 0 of 4 between real NIST editions |
| Tenant isolation | Met | every document, question and retrieval route; SQLite and PostgreSQL tests |
| User accounts, permissions, read audit log | **Not met** | keys per tenant only ([SECURITY.md](SECURITY.md)) |
| Encryption at rest | **Not met** by the application | host disk encryption required |
| Abuse controls | Met for one process | rate limits per tenant, per client address for failed keys; parse time limit |
| Disclosure when text leaves the machine | Met | status note for an Ollama server at a network address; nothing leaves by default |
| Dependencies | Met on 2026-12-07 | `pip-audit`: prod, dev and ml locks clean (CPU torch not on PyPI, skipped); `npm audit`: 0 vulnerabilities including development tools |
| Tests | Met | backend 652 passed, 11 skipped (the PostgreSQL tests, run separately: 11 passed); front end 114 passed; browser journey 24 of 24; online demo 20 of 20 |
| Regression gate | Met | `scripts/eval_gate.py`, 61 limits on six development sets; CI runs the three offline sets |
| Documentation | Met | README, ARCHITECTURE, SECURITY, PRIVACY, TESTING, EVALUATION, KNOWN_LIMITATIONS, REGULATORY_WORKFLOW, this page |
| Customer validation | **None** | no customer or consultant has used or assessed GroundedAI |

The test counts are from the development laptop (Windows 11, Python 3.12.7, Node 24), not from
a CI run of this branch: the branch has not been pushed.

## Not done in this round, by instruction

* Nothing was pushed, merged, released or deployed. The live API and the live demo still run
  `main`.
* No customer, prospect or other person was contacted.

## Deploying this branch to the live service (owner decision)

1. Review the branch, push it and open a pull request; wait for CI (the new answer-quality gate
   runs in the evaluation job).
2. Make a copy of the Neon database before merging.
3. Merge and let Render deploy. The container runs migrations 0003 (`tenant_id`; existing
   documents move to the `default` tenant) and 0004 (pages without text) at start-up.
4. Run `python scripts/check_cloud_deployment.py` against the live URL.
5. Decide whether pilot users get member keys (`GROUNDEDAI_TENANT_API_KEYS` in Render).
6. Decide on the page limit: the free instance allows 100 pages, so the 175-page MDR is refused.
   Indexing it locally needed 143 MB and 26 s; the instance's 0.1 CPU has not been measured.
7. Publish the browser demo from `main` (the Pages workflow), then check it in a browser.

## Before confidential documents

User accounts or single sign-on; per-document permissions; key rotation without restart; an
audit log of reads; encryption at rest; backup, retention and deletion that reaches backups; a
data-processing agreement and a decision on the hosting region; an external security review.
See [PRIVACY.md](PRIVACY.md).

## Before claiming answer quality to customers

1. Replace or complement the lexical relevance gate with a semantic relevance signal, developed
   on new development questions; the 14 held-out false refusals show where it fails.
2. Write a new held-out test split (the MDR test split has now been used), ideally with a second
   annotator, the consolidated MDR text and IVDR documents.
3. Run a pilot with real users on public documents and record what they ask and where answers
   fail. There is no such evidence yet.
