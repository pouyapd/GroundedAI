# Question-writing specification: regulatory documents v2 (development and test)

You write evaluation questions for an evidence-discovery tool used by medical-device regulatory
consultants. The tool answers a question only from the supplied documents, quoting the exact
sentence and page, and should refuse when the documents do not answer. Your questions will be
used to measure it. You have NOT seen the tool and must not try to: write questions the way a
regulatory consultant or QA/RA specialist would actually ask them while working, from the
document text only.

## Input

Text files, one per document, as the tool extracts it; pages are marked `===== PAGE n =====`:

| Split | Key | File | Document |
|---|---|---|---|
| dev | `mdcg-2019-11-2019` | `dev/mdcg_2019_11_orig.txt` | MDCG 2019-11, Qualification and classification of software (October 2019, original) |
| dev | `mdcg-2019-11-rev1` | `dev/mdcg_2019_11_rev1.txt` | MDCG 2019-11 Rev.1 (June 2025), same subject, revised |
| dev | `mdcg-2019-16-rev1` | `dev/mdcg_2019_16_rev1.txt` | MDCG 2019-16 Rev.1, Cybersecurity for medical devices (July 2020) |
| dev | `mdcg-2020-3-rev1` | `dev/mdcg_2020_3_rev1.txt` | MDCG 2020-3 Rev.1, Significant changes to legacy devices (2023) |
| test | `mdcg-2019-9-2019` | `test/mdcg_2019_9_orig.txt` | MDCG 2019-9, Summary of safety and clinical performance (August 2019, original) |
| test | `mdcg-2019-9-rev1` | `test/mdcg_2019_9_rev1.txt` | MDCG 2019-9 Rev.1 (March 2022), same subject, revised |
| test | `mhra-sw-v1.10g` | `test/mhra_sw_v110g.txt` | MHRA, Medical device stand-alone software including apps (including IVDMDs), v1.10g (UK) |

## Output

Two files, `dev/questions.jsonl` and `test/questions.jsonl`, one JSON object per line, plus
`dev/editions.jsonl` and `test/editions.jsonl` (see "Edition changes"). Write only into your
output folder.

Fields of a question:

```json
{"id": "d001", "category": "factual", "question": "...", "expected_behavior": "answer",
 "evidence": [{"doc": "mdcg-2019-16-rev1", "quote": "exact text copied from the file"}],
 "evidence_pages": [12], "answer_must_include": ["IIa"], "reference_answer": "...",
 "tags": ["numeric"], "scope": ["mdcg-2019-16-rev1"], "notes": "optional"}
```

* `id`: `d001`... for dev, `t001`... for test.
* `category`: one of `factual`, `multi_chunk`, `unanswerable`, `out_of_scope`, `ambiguous`,
  `conflicting`.
* `expected_behavior`: `answer` (factual, multi_chunk), `abstain` (unanswerable, out_of_scope),
  `answer_or_clarify` (ambiguous), `flag_conflict` (conflicting).
* `evidence`: for answerable questions, one or more quotes **copied exactly** from the text file
  (same words, same spelling, same punctuation; line breaks may be written as one space). 10 to
  ~250 characters; a quote must lie on **one page**, and `evidence_pages[i]` is the page of
  `evidence[i]`. Choose the shortest quote that fully supports the answer, including any
  condition or exception it depends on. Do not quote a table of contents or a running header.
  Unanswerable and out-of-scope questions have no evidence (empty list); for a near-miss you may
  name the nearby passage in `notes`.
* `answer_must_include`: the key facts a correct answer must contain, as short strings that
  appear **verbatim in the evidence quote** (case-insensitive). Alternatives separated by `|`
  ("10 years|ten years"). Keep them minimal and unambiguous: the value, class, deadline, role or
  term that answers the question, plus the qualifier for `qualifier` questions. Empty for
  questions that must be refused.
* `scope`: the document key(s) the user would select under "Search in". Usually the one
  document that holds the answer. For refusal questions: all documents of the split that are on
  the same subject. For conflicting questions: both editions.
* `tags`: finer labels from this list: `numeric`, `date`, `entity`, `definition`, `list`,
  `procedure`, `vocabulary`, `qualifier`, `near-miss`, `edition`.

## Mix per split (about 60 questions each)

| Kind | Dev | Test | How |
|---|---|---|---|
| Direct factual | 20 | 20 | One fact stated in one place. Mix numbers, dates, roles (who must do what), classes, definitions, lists. |
| `vocabulary` | 10 | 10 | Answerable, but asked in the words a practitioner would use, **not** the document's own key words (e.g. "maker" for "manufacturer", "deadline" for "within 15 days", "hack" for "unauthorised access", "app" for "software"). At least one asked content word must not occur in the evidence. Still factual/answer. |
| `qualifier` | 8 | 8 | The answer depends on a condition or exception stated next to it ("unless", "except", "provided that", "only if", "where"). `answer_must_include` contains the main fact **and** the qualifier's key word(s). |
| `multi_chunk` | 5 | 5 | Needs two passages (different sections or pages); one evidence quote per passage; key facts from each. |
| `unanswerable` (`near-miss`) | 6 | 6 | The document discusses the topic, but not the specific detail asked (an amount, a deadline, a named body, a number that is not stated). Verify by searching the whole file for every plausible wording that the detail is really absent. |
| `out_of_scope` | 4 | 4 | A realistic regulatory question on a subject these documents do not cover (e.g. a fee, another regulation's article, a country's procedure). |
| `ambiguous` | 3 | 3 | A question with two reasonable readings in these documents; a good answer states one reading with evidence or asks which is meant. Give the evidence of the main reading. |
| `conflicting` (`edition`) | 4 | 4 | Asked about the subject in **both editions**, where the original and the revised edition say different things (a changed requirement, value, example, classification or wording that changes meaning). Evidence: one quote from each edition; `answer_must_include`: the differing value or term from each edition. |

Distribute questions across all documents of the split and across the whole length of each
document (beginning, middle, end, annexes); do not take more than three questions from one page.
For the test split, ask roughly half about the MHRA document and half about the MDCG 2019-9
editions (most non-edition questions about Rev.1).

## Rules

* Write every question so it stands alone (no "this document", "the above"); a consultant would
  name the subject ("Under MDCG 2019-16, ...", or just ask the question). Do not copy a whole
  sentence of the document into the question; except for `vocabulary` questions, normal
  overlap of key terms is fine and realistic.
* The answer must be determined by the text. If you are unsure, drop the question.
* Do not invent facts. Do not write questions that require legal interpretation beyond the text.
* Questions in the dev and test files must not overlap in content.
* Be especially careful with `unanswerable`: search the whole document file for the concept,
  synonyms and numbers before keeping one.

## Edition changes (`editions.jsonl`)

For each edition pair (dev: MDCG 2019-11 2019 → Rev.1; test: MDCG 2019-9 2019 → Rev.1), list the
**meaningful** differences between the two texts, one JSON object per line:

```json
{"id": "e001", "old_doc": "mdcg-2019-9-2019", "new_doc": "mdcg-2019-9-rev1",
 "type": "added|removed|modified", "old_page": 7, "new_page": 7,
 "old_quote": "exact text from the old edition (empty for added)",
 "new_quote": "exact text from the new edition (empty for removed)",
 "description": "what changed in meaning", "official": false}
```

* Meaningful: a change in a requirement, value, scope, example, definition, classification,
  procedure, reference or responsibility. Not meaningful (do not list): page headers and
  numbers, dates on the cover, typography, reflowed lines, fixed typos that change nothing.
* Quotes copied exactly, on one page each, as short as possible (the changed sentence).
* `official: true` for a change that the revised document itself lists in its own change
  history or change table (quote that table in `notes`), false otherwise.
* You may compare the files with any method (reading, a diff tool you write), but every listed
  change must be read and judged by you. For the 2019-11 pair, which changed a lot, list at least
  the 25 most important changes and say in a file `dev/editions_README.md` whether the list is
  complete or a sample.

## Finally

Write `README.md` in your output folder: how you worked, how long, what you are unsure about
(list ids), and any question you think is borderline. Do not claim review by a regulatory
professional: there is none.
