# Working with public EU medical-device documents (MDR, IVDR, MDCG)

GroundedAI can help you **find and quote** passages in public regulatory documents: Regulation
(EU) 2017/745 (MDR), Regulation (EU) 2017/746 (IVDR) and the guidance of the Medical Device
Coordination Group (MDCG). Each answer is made of sentences from the documents, with the page
they are on.

**It is not a compliance tool.** It does not classify a device, decide conformity, interpret the
law, track amendments or replace a regulatory professional. An answer is a pointer to text that
you must read in the official source. Only the printed Official Journal of the European Union is
authentic.

## 1. Get the documents

* **The regulations:** from EUR-Lex or the EU Publications Office. Use the **consolidated**
  version for the law as it stands today; the original publication (OJ L 117, 5.5.2017) does
  not contain later amendments, for example to the transitional provisions.
* **MDCG guidance:** from the European Commission's medical-devices pages on
  health.ec.europa.eu. Guidance documents are revised (Rev.1, Rev.2 ...) and a revision is
  sometimes published at the old URL, so note the revision and date printed in the document.
* **The benchmark's copies:** `python scripts/fetch_regulatory_corpus.py` downloads the four
  PDFs used in GroundedAI's evaluation (MDR 2017/745 as published in 2017, MDCG 2019-11 Rev.1,
  MDCG 2020-1, MDCG 2021-24 Rev.1) and refuses any file whose SHA-256 differs from the one
  recorded.

Record, for each file: where it came from, the date you downloaded it, and the version or
revision. GroundedAI stores the file's SHA-256 hash, which identifies the exact file.

## 2. Run GroundedAI where the documents fit

Public regulatory documents can go anywhere, but long ones need room:

* **Locally** (`groundedai serve`, see the README): the default limits (10 MB, 300 pages) accept
  the MDR (175 pages, 1.5 MB). Nothing leaves your machine with the default settings.
* **The browser demo** has the same limits and keeps the file in your browser. Tick *Keep my
  documents in this browser* if you want it back after a reload. Indexing runs as WebAssembly on
  one thread, and a document as long as the MDR has not been timed there.
* **The free cloud API** refuses PDFs over 100 pages.

## 3. Upload and check the document

On **Documents**, upload the PDF and wait for *Ready*. Check that the page count is right and
that no pages are listed as *Not searched*. Scanned pages are read by OCR when it is installed
and listed as *Read by OCR*; quotes from them are marked in answers and should be checked
against the page. Pages OCR could not read reliably, and figures, are listed as *Not searched*
with the reason. The official PDFs of the MDR, IVDR and MDCG guidance have a text layer.

## 4. Ask

* **Choose the document under *Search in*.** A question about one guidance document should not
  pull passages from another.
* **Ask for one fact at a time.** In full quality (models downloaded) a question may use other
  words than the document. In light mode, **use the document's own words**: it refuses when a
  content word of the question does not occur in the retrieved text.
  From the development questions:
  * "Which class applies to software that monitors vital physiological parameters whose
    variations could result in immediate danger to the patient?" → answered, class IIb, quoted
    from MDCG 2019-11 Rev.1.
  * "An app watches vital signs where changes could put the patient in immediate danger: which
    risk class is it?" → *not enough evidence*: "watches" and "signs" are not in the text.
* **Questions the documents do not cover are refused.** Notified-body fees, FDA 510(k)
  requirements, which version of IEC 62304 to apply and penalties were all refused on the MDCG
  software guidance.

## 5. Read the answer

* **Open the quote's page in the PDF and read the passage around it.** The quote is always
  verbatim and on the page given, but it can be beside the point. On the development set, "Are
  hospital information systems medical devices?" was answered with a sentence about software
  that monitors devices *in* hospital systems. On the held-out MDR test, 5 of 33 answers quoted
  real text that did not answer the question.
* ***Not enough evidence*** means the retrieved passages do not contain what was asked. It
  does not mean the document is silent: rephrase with the document's terms, or ask about a
  specific article, rule or annex. If the document has pages without text, the answer names them.
* **Statement badges** say whether each statement's words and figures were found in a passage.
  They do not check meaning.

## 6. Several versions

Upload both editions and open **Compare**. It lists the sentences the later edition changed,
added or removed, with the page in each edition, and points out changed figures, units, limits,
conditions, obligation words (shall, should, may), classes and references; *Check first* shows
those. Running headers, page numbers, cover labels, footnote renumbering and abbreviations are
listed apart. Export the list as CSV or the report as Markdown for your change assessment. It
found every change that the revised MDCG documents list themselves (35 of 35 and 4 of 4), but
some reported changes are only sentences cut differently (10 of 37 on the held-out pair). It
does not judge whether a change matters for your device, and it never says which edition
applies.

When you ask a question across both editions and their quoted values differ, the answer shows a
note with both values.

## 7. Keep your own record

The server does not store questions or answers; the web interface keeps the last answers in
your browser tab. If an answer matters for your work, use *Download record (JSON)* or *Copy
record (Markdown)* under the answer: it holds the question, the quotes, their pages and the
document's hash. Keep it in your own files.

## How well it works

| Set | Mode | Answerable questions correct | Shown answers correct | Unanswerable questions refused |
|---|---|---|---|---|
| MDCG development, 4 documents (53 questions) | full | 34 of 43 | 0.81 | 10 of 10 |
| MDCG 2019-9 and MHRA software guidance (60 questions, held out, one run) | full | 26 of 43 | 0.60 | 8 of 10 |
| MDR test (37 questions, held out, one run) | light | 14 of 33 | – | 4 of 4 |

In every set every quote was verbatim and on the page given. Four in ten answers shown in the
held-out full-quality run were wrong: the quote was real but not the answer. IVDR documents are
not in the benchmark yet. Details:
[EVIDENCE_QUALITY_2026-12.md](EVIDENCE_QUALITY_2026-12.md) and
[KNOWN_LIMITATIONS.md](KNOWN_LIMITATIONS.md).

## Confidential documents

Technical documentation, clinical data and other non-public files belong only on a local
installation on your own machine, with the default generator and embedder. A shared deployment
does not yet have what confidential work needs; see [PRIVACY.md](PRIVACY.md) and
[RELEASE_READINESS.md](RELEASE_READINESS.md).
