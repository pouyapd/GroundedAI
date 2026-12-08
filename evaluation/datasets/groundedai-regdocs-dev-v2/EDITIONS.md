# dev/editions.jsonl - MDCG 2019-11 (October 2019) to MDCG 2019-11 Rev.1 (June 2025)

**Status: intended to be complete for meaningful changes. It is not a sample.** It has 62 entries:
39 added, 20 modified and 3 removed. 35 of them are marked `official`.

## How the list was made

1. A sentence-level diff that ignores whitespace (`tools/sentdiff.py`, output in
   `tools/diff_2019_11.txt`) produced 95 hunks. Table-of-contents lines were skipped.
2. I read every hunk and judged it by hand. Every quote in the file was checked by
   `tools/verify.py` against the stated page.
3. `official: true` is set only when the change falls under a line of the Rev.1 change table
   (Rev.1 page 2). That line is quoted in `notes`. The table covers these sections:
   - 1 scope;
   - 3 intended purpose and modular MDSW;
   - 3.1 Annex XVI;
   - 3.2 new examples;
   - 4.2.1 Rule 11(a) prevention examples;
   - 7 Modules;
   - Annex I c.1 EHR and EHDS;
   - Annex IV new class I example.

   Changes in other places are `official: false`, even when they are substantive. Examples are
   the new telemedicine statements, speech-to-text, the "appropriate level of clinical
   evidence" wording, and the new references to MDCG 2021-24, 2020-16, 2023-4 and 2024-11.

## Granularity

- When one new passage holds several distinct requirements, I made one entry per requirement.
  The modules section (7) and the EHR/EHDS text (c.1) are examples.
- Long lists of new examples (section 3.2) have one entry per example. There are two
  exceptions:
  - The "add new functionalities" example covers its three sub-bullets.
  - The blood glucose reader entry also stands for the app that enhances a self-testing IVD and
    the blood gas analyser example, which appear next to it on Rev.1 page 12.
- The schizophrenia, musculoskeletal and phantom-limb examples each have their own entry.
- For added text, `old_page` is the page of the 2019 edition where the text would have been. For
  removed text, `new_page` is the corresponding page in Rev.1.

## Excluded as not meaningful

I read these and left them out:
- re-numbering of footnotes, sections and the table of contents;
- the cover page and dates;
- "medical device software" written as "MDSW" throughout;
- bullet formatting and reflowed lines;
- typo fixes;
- relocated footnotes, such as the IMDRF N12 footnote and the "Further horizontal Guidance … can
  be found at" paragraph, which moved from 2019 p16 to Rev.1 p18;
- light rewording that keeps the meaning:
  - the Rules 9/10/12 sentence;
  - "Usually" dropped in the CIS/PDMS text;
  - the HIS definition wording ("are not in themselves qualified");
  - "In general," dropped from Decision Support Software;
  - "Software for a medical purpose is rapidly evolving" dropped;
  - the order of the words in Note 2 ("has a medical purpose and also drives or influences");
  - the apps "regardless of their location" wording;
  - the lifecycle Note moved into section 8;
  - "ventilation systems" changed to "ventilation system".

These are judgement calls. A reviewer could reasonably add some of them, for example the
move of the lifecycle note into the main text of section 8.
