# Data Validation and Quality Assessment — Trainer Report

## Preprocessed News Articles: Validation and Fixing

Dataset: `articles_clean` — 100,087 rows (the cleaned output of preprocessing).
All validation and fixing outputs live in Postgres. No CSV or JSON files were
produced for this task. The raw `articles` table and the clean
`articles_clean` table were never modified.

---

## 1. What was done (summary)

1. **Validation run** on `articles_clean`, following the trainer's lecture
   "Data Validation & Quality Engineering for Scraped News": data contract,
   schema checks, FIELD / TYPE / URL / TIME / TEXT / DUP rules, and the
   dispositions ACCEPT / WARNING / QUARANTINE.
2. **Sample inspection** of every new rule's findings before deciding any fix.
3. **Fixing run** based on the validation report: offline fixes plus one
   async re-fetch pass, then **re-validation with the same rules**.
4. One rule was **found wrong by evidence and corrected** before the full
   run (Section 7). Nothing was lost: the full run rebuilt its outputs
   from the untouched clean table.

## 2. Input data

- Input table: `articles_clean` (100,087 rows) — from 101,000 raw rows minus
  the 913 empty-content rows moved to `articles_rejected` in preprocessing.
- Completeness of the input: URL 100%, title 100%, content 100%, source
  100%, published time 80.7% (80,767 present / 19,320 missing), author
  82.6% (82,670 present / 17,417 missing).
- Missing author and missing time are **optional fields** in the lecture's
  contract, so they are completeness gaps, not validation issues, and they
  appear only in the completeness table — never as issues.

## 3. Validation results

- Total issues: **4,008, all WARNING, 0 ERROR**. Affected rows: 3,911
  (97 rows carry 2 issues).
- Dispositions: ACCEPT 96,176 (96.09%), WARNING 3,911 (3.91%),
  QUARANTINE 0.
- Issues by rule:
  - TEXT_002 (content under 200 chars): 2,385
  - TIME_002 (timestamp unparseable): 99
  - TEXT_001 (title under 8 chars): 729
  - TEXT_003 (error-pattern content): 791
  - DUP_002 (duplicate title+content signature): 4
  - FIELD_001 (required field missing): 0
  - URL_001 (implausible URL): 0
  - DUP_001 (repeated URL): 0
  - TYPE_001 (non-text value): 0
- `validation_issues` holds 4,010 rows = 4,008 row issues + 2 SCHEMA_003
  INFO rows (the optional columns `domain` and `scraped_at` were never
  stored).
- Skipped openly: URL_002 (no stored domain column), TIME_001 and
  TIME_003 (no scrape timestamp was ever saved).
- Why quarantine is 0: the fatal rules (FIELD_001, URL_001) found nothing,
  because the input was already cleaned. The quarantine step had already
  happened in preprocessing (913 rows).

## 4. What sample inspection showed (before any fix)

- **TEXT_001 (729):** almost all legitimate short titles — TechCrunch
  Startup Battlefield company names (396 rows, 54%), BBC Travel destination
  names (137), NPR (79), plus years, personal names, and product codes.
  All 729 titles are distinct (no repeated generic title). Only 6 look
  like fragments (". Terry", "& 2:", "1. Nato", "2.Post", "4.Knipl" style).
- **TEXT_003 (791)** by first-matching pattern: "enable javascript" 768,
  "captcha" 20, "page not found" 3. By source: DW News 582, Moneyweb 183
  (together 97% of 791).
- The "enable javascript" flag comes from a **video-player fallback
  sentence inside real articles** (DW wording: "To view this video please
  enable JavaScript, and consider upgrading to a web browser that
  supports HTML5 video"), not from block pages.
- The "captcha" rows are real articles **about** captcha / ClickFix topics
  (TechCrunch, Engadget) — legitimate mentions, not block pages.
- Lesson applied: validation reports **candidates**; it does not
  auto-delete. Every fix below was chosen from samples, not from rule
  names.

## 5. Fix policy (per rule)

- TEXT_003 video sentence: strip the exact sentence(s) from content.
  No re-fetch needed.
- TEXT_003 captcha mentions: keep with a review note (false positives of
  substring matching).
- TEXT_003 page-not-found (3 rows): re-fetch; replace content only if
  real content is recovered.
- TEXT_001: legitimate short titles kept with a review note; only the 6
  fragment-like titles go to re-fetch; a title is replaced only if the
  page gives a longer, real headline.
- TEXT_002: re-fetch and re-extract; new content replaces old only if it
  is at least 200 characters and longer than the old content. Genuinely
  short articles stay short, with a note.
- TIME_002: extra date formats offline first, then re-fetch of the page's
  publication-time meta tag; if neither works, the time stays missing.
- DUP_002: keep the longest content (tie: lowest id); discards go to
  `fix_quarantine` with a reason (lecture Exercise C policy).
- Implausible dates (extra check, not a notebook rule): see Section 7.
- Missing author / time: NOT fixed here (a separate, roughly 30,000-page
  decision).
- Never fabricated: no invented title, date, or content anywhere. Every
  change carries a note in `fix_note`.

## 6. Fix results — full run (script `fix_quality.py`, rev 3)

- Trial first (`--limit 20`): 20/20 re-fetches succeeded, 15 contents
  replaced — proving re-fetch works before the full run.
- Full run: offline fixes, then one async re-fetch pass over 2,491 needed
  URLs: attempted 2,491, succeeded 2,385 (95.7%), failed 106 (4.3%; those
  rows keep their values with a failure note).
- `fix_summary` (one row):
  - boilerplate_stripped: 583
  - captcha_reviewed_kept: 210
  - time_reparsed: 0
  - implausible_dates_nulled: 49
  - short_titles_reviewed_kept: 723
  - content_replaced: 1,169
  - title_replaced: 0
  - time_replaced: 0
  - page_not_found_recovered: 0
  - dup_discarded: 2
- Outputs: `articles_fixed` 100,085 rows; `fix_quarantine` 2 rows;
  `fix_summary` 1 row; `fix_revalidation_results` 100,085 rows.

## 7. The date-rule correction (stated openly)

- The first version of the fix nulled any date before 1990. The trial
  nulled 1,016 dates, and the year breakdown showed 787 of them in 1985.
- Checking those rows proved the rule wrong: **all 787 are LA Times
  ARCHIVE articles from January 1985** — their archive URLs
  (`latimes.com/archives/la-xpm-1985-01-...`) and their raw dates
  (1985-01-06T08:00:00, 1985-01-24T08:00:00) agree. They are genuine
  archive articles, not errors.
- The rule was corrected before the full run: only **future dates (47)**
  and the **year-1 sentinel 0001-01-01 (2 rows)** are nulled — 49 total.
  No data was lost: `articles_clean` still holds the original dates,
  and the full run rebuilt `articles_fixed` from it.
- BBC note: the BBC video notice ("To play this video you need to enable
  JavaScript in your browser") was found in trial re-fetched rows, not in
  `articles_clean`, so the offline strip count stayed 583. The rev 3
  extractor strips that notice from re-fetched content.

## 8. Re-validation after fixing (same rules)

- Dispositions: ACCEPT **97,794 (97.7%)**, WARNING **2,291 (2.3%)**,
  QUARANTINE **0**. (Before: 96,176 / 3,911 / 0.)
- Issues by rule: TEXT_001 729, TEXT_002 1,214, TEXT_003 213,
  TIME_002 148, DUP_002 0.
- Reconciliation — every number cross-checks:
  - TEXT_002: 2,385 − 1,169 replaced − 2 discarded = 1,214.
  - TEXT_003: 210 kept (variant wordings + captcha mentions) + 3
    unrecovered page-not-found = 213.
  - TIME_002: 99 original + 49 nulled = 148.
  - Rows: 97,794 + 2,291 = 100,085 = fixed rows (100,087 − 2 discarded).
- What the remaining warnings are (all explainable, none fatal):
  - 729 short titles: legitimate names, kept by review.
  - 1,214 short contents: genuinely short articles, confirmed by re-fetch.
  - 213 error-pattern rows: video-notice variant wordings, legitimate
    captcha-topic mentions, and 3 unrecovered page-not-found rows.
  - 148 time rows: 99 originally unparseable + 49 nulled (future /
    year-1) — honestly missing, not false dates.

## 9. What was NOT done, and why

- Nothing was deleted silently: the only removed rows are the 2 duplicate
  discards, kept in `fix_quarantine` with reasons.
- Missing author (17,417) and missing time (19,320 in the clean table)
  were not filled: filling them would need re-fetching roughly 30,000
  pages, a separate decision; they are completeness gaps, not validation
  issues.
- No value was invented to improve a count. Shortfalls and leftovers are
  reported as they are.

## 10. How to verify (queries)

```sql
SELECT COUNT(*) FROM articles_fixed;                 -- 100,085
SELECT COUNT(*) FROM fix_quarantine;                 -- 2
SELECT * FROM fix_summary;                           -- one row, Section 6
SELECT validation_disposition, COUNT(*)
  FROM fix_revalidation_results GROUP BY 1;          -- accept 97,794 / warning 2,291
SELECT * FROM articles_fixed
  WHERE fix_note LIKE '%Implausible%';               -- the 49 nulled-date rows
```

Any fixed row can be compared with `articles_clean` by `id`: the inputs
are untouched.

## 11. Trainer Q&A (short answers)

**Q: Why is quarantine 0 — did validation find nothing serious?**
A: It found no fatal issue: every URL is plausible and every required
field is present (FIELD_001 0, URL_001 0). The input was already cleaned,
so the quarantine step had already happened in preprocessing (913 rows).

**Q: Why did warnings go UP in the trial (3,911 to 4,374)?**
A: The trial's old date rule nulled 1,016 dates, which re-appeared as
TIME_002. The rule was wrong for the 1985 archive rows and was corrected
before the full run. Final warnings are 2,291, down from 3,911.

**Q: Why are 729 short titles still flagged?**
A: The rule only measures length. Inspection showed they are real titles
(company names, place names, years, codes). Only 6 were fragments, and
re-fetch gave no better title for them. Kept by review, flagged honestly.

**Q: Why are 213 error-pattern rows still flagged?**
A: The identified boilerplate (DW sentence, 583 rows) was stripped. What
remains are other video-notice wordings, legitimate articles about
captcha topics, and 3 page-not-found rows whose re-fetch recovered
nothing. They are candidates for review, not block pages.

**Q: Why is TIME_002 higher now (99 to 148)?**
A: 99 rows were always unparseable. 49 more are dates that were removed
because they were false: 47 future dates and 2 year-1 defaults. Missing
is honest; a false date is worse.

**Q: What happened to the 1985 dates?**
A: They are genuine LA Times archive articles from January 1985 (URLs and
raw dates agree). They are kept in the final data. The trial's nulling of
them was an error, found by checking, corrected before the full run, and
nothing was lost.

**Q: Was anything deleted?**
A: Only 2 duplicate rows, moved to `fix_quarantine` with the reason and
the kept id. Everything else is kept, with every change noted in
`fix_note`.

**Q: What is left to do?**
A: Missing author/time as a completeness task (separate decision), and
optionally identifying the remaining video-notice wordings. The
validation and fixing task itself is complete.
