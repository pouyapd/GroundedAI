# Test suites: how they are built and checked

A DocStress suite is a small set of fictional documents written as data, with a known answer for
every question. DocStress renders the documents itself, so after any edit it still knows the
correct answer, the page that shows it and the sentence that states it. This page explains how
the built-in suites were made, which rules a suite must pass, and what the suites cover and do
not cover.

## The six built-in suites

All companies, products, people and figures are invented. No suite is taken from, or modelled
on, a real document set, and none of the evaluation sets of the earlier GroundedAI project is
used.

| Suite | Domain | Documents | Facts (in tables) | Units | What makes it hard |
|---|---|---|---|---|---|
| `arden_hx200` | industrial equipment | operating manual, datasheet, service bulletin | 11 (3) | °C, V, W, bar, dB(A), h, kg, mm, months | the bulletin changes a figure from the manual; values in a datasheet table |
| `northwind_handbook` | HR policy | employee handbook, HR notice | 9 (2) | days, h, weeks, months | long numbered prose; several figures in the same unit close together; one answer is only in the later notice, while the handbook still states the older limit (2 days) |
| `kestrel_sla` | cloud service terms | service level agreement, service description, support policy | 9 (5) | %, GB, days, h, min | mostly tables; response times for two priority levels side by side; the service credit sits next to other percentages (95%, 50%) that apply under another condition |
| `vela_centrifuge` | laboratory equipment | user guide, datasheet, safety notice | 10 (3) | °C, W, dB(A), kg, mL, min, months, rpm | a safety notice limits the speed of one rotor; minimum and maximum temperature in one sentence |
| `harbor_ebike` | consumer product | owner's manual, specification sheet, dealer service notice | 10 (4) | %, Wh, bar, h, kg, km, km/h, months | km and km/h in the same document; two different weights (bike and battery) |
| `orchard_fire_safety` | building safety | fire safety manual, evacuation plan, inspection schedule | 8 (2) | days, h, m, min, mm, months | numbered clauses; distances, times and intervals that share units |

Together: 57 facts, 676 tests per target (each fact asked on the original documents and on every
edit that applies to it). The question types are direct questions about one figure, each with two
paraphrases; every answer is a single number with a unit.

## How a suite is written

A suite is one JSON file in `backend/docstress/suites/`. The JSON file is the source of truth;
nothing generates it at run time.

* **Facts** have an id, the document they belong to, a short label, a value with a unit and an
  alternative value (the figure a `value_change` edit switches to, and the outdated figure in a
  `superseded_edition` edit).
* **Documents** are lists of blocks: headings, paragraphs and two-column tables. A fact appears
  in exactly one block, as a placeholder such as `{fact:max_speed}`. The renderer writes the
  value there in the form the edit asks for.
* **Questions** name one fact and give the question text and paraphrases.
* **Optional text** for edits: `filler` (neutral sentences that `boundary_shift` inserts before a
  fact) and `superseded_notice` (the paragraph that marks an older edition). Each suite uses
  wording that fits its domain; without them the defaults written for `arden_hx200` are used.

The documents were written to look like ordinary documents of their kind: headings, numbered
sections, short tables, cross-references between documents, and figures that are close to, but
not, the answer (distractors). Distractors are written in words or with a different unit, so they
cannot match the expected value.

## Rules a suite must pass

`Suite.from_dict` refuses a suite that breaks any of these rules, with a message that names the
fact and the document. They keep the ground truth exact.

| Rule | Why |
|---|---|
| Every fact is placed exactly once, in its own document | the expected page and sentence are known |
| A fact's value and alternative differ | a `value_change` really changes the answer |
| No value, alternative or restated form of a fact is written literally anywhere else in the documents | a stray "12 months" elsewhere would let a wrong passage look correct |
| No two facts can be read as the same value (including restated units, e.g. "100 km" and "100 kilometres") | the oracle can tell which fact an answer states |
| Filler and notice text contain no digits and state no fact value | layout edits add no figures |
| Fact labels and table labels are at most 38 characters | table rows keep their layout in every edit |
| Every question names a known fact | |

The values are matched with their unit and its accepted spellings, so "8 bar" does not match
"18 bar", and "100 km" does not match "100 km/h".

## How variants are generated

The edit families are code (`backend/docstress/edits.py`), the same for every suite:

| Family | Variants per fact |
|---|---|
| `value_change` | 1: the alternative value |
| `unit_restate` | 1, when the unit has a written-out form (not for days, weeks, months) |
| `boundary_shift` | up to 6: a page break just before or just after the value, and 150, 300, 450 or 600 characters of filler before the fact's block |
| `structure_change` | 1: sentence to one-row table, or table row to sentence |
| `superseded_edition` | 1: an older edition of the fact's document with the alternative value, marked as superseded |
| `question_paraphrase` | 2: the suite's paraphrases |

An edit that cannot change anything is not generated (for example a page break after a value
that ends its sentence). Every generated variant is checked to differ from the original, and the
same variant always renders to byte-identical PDFs.

## How the suites are checked

Every suite is checked in the test suite (`backend/tests/docstress/test_methodology.py`) and in
the benchmark (`scripts/docstress_benchmark.py`):

* the reference control, which answers from the ground truth, passes every test, and the blind
  control (answer only) reports the other stages as unobservable;
* each planted bug (lost table rows, missed values after a page break, outdated answer, wrong
  page cited) is found at its own stage in every test where it can show, with no misses and no
  false alarms (`docstress validate`);
* every edit family produces variants, every variant changes something, and the expected and
  forbidden values follow the edit;
* rendering is deterministic, and the text in the PDFs matches the text DocStress expects;
* a failure replays byte for byte and shrinks to a smaller case that fails the same way.

The planted-bug counts per suite are in [BENCHMARK.md](BENCHMARK.md).

## What the suites do not cover

* **Clean, generated layouts.** Single-column, text-based PDFs. No scans, OCR, multi-column
  pages, images, headers that repeat across columns, or complex tables (merged cells, more than
  two columns).
* **One kind of question.** Each question asks for one figure with a unit. Names, dates,
  procedures, yes/no questions, lists and questions that combine several facts are not tested.
* **English only.**
* **Small documents.** Two or three documents of one to three pages per suite. Retrieval over
  hundreds of documents is not tested.
* **Written by one author.** The six suites share a style. A system tuned to that style could
  do better here than on real documents. More suites from other authors would reduce this.
* **Synthetic is not real.** Results on these suites show how a system reacts to specific,
  controlled changes. They do not estimate accuracy on real document collections.

## Adding a suite

1. Copy a suite JSON file and change it. Keep the rules above in mind; loading the suite will
   point out any that fail.
2. Run `docstress run --suite your_suite --target reference --target reference-blind` (every
   test must pass) and `docstress validate --suite your_suite` (no misses, no false alarms).
3. Add it to `backend/docstress/suites/` to make it built-in. The methodology tests then cover it
   automatically.
