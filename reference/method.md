# How the numbers are made

## Inputs

- **Usage**: revenue orders from ucd-core-financials (`out/internal/data/orders.csv`), or a PPMS
  Overall core usage report export. Each PPMS group is one PI. Aliases in `impact-config.yaml`
  move internal billing lines to the real PI. Groups that are not a person (a company, a
  department account) are skipped and listed in `summary.json`.
- **Core users**: PIs with at least one revenue order completed in the window, minus `exclude_pis`.
- **Core papers**: papers that name the core, from the ucd-core-financials publications check
  (plus any a reviewer marked as done in the core).

## Grants held by core users

1. **Match.** For each core user, NIH RePORTER is searched by PI name. A project counts only when
   the last name matches exactly, the first name matches (first three letters, or initial), **and**
   the awardee organisation matches the PI's institution: the home campus, or the institution
   confirmed in `institutions.csv`. Name matches at another institution are not counted; they go
   to the "To review" sheet. Strict on purpose: **the count is a floor**.
2. **Each grant once.** Projects are grouped by core project number (e.g. `R01GM123456`).
   Subprojects of centre and programme grants are excluded. A grant held by two core users counts
   once. The core's own grants (`own_grants`) are never counted.
3. **Which grants: active when used.** This rule is fixed. A grant counts only if it was active
   on a date its holder ordered from the core inside the window. "Active" means the order date falls
   in the grant's project period: the earliest project start to the latest project end across the
   grant's matched RePORTER records. The window only picks which orders are looked at. A grant held
   by two core users counts if either one qualifies, and only the users who qualify are listed.
   Matched grants that fail this rule are listed in `internal/nih_not_active_when_used.csv`.
4. **Dollars: the person's choice.** Set `grant_dollars` in `impact-config.yaml`, or `--dollars`
   for one run. The grant count is the same under every choice. `summary.json` records the choice
   in `dollar_rule` and `dollar_rule_text`, and every dollar fact names it.
   - `ordered_years` (default, strictest): the award records for the grant's budget year(s) in
     which a holder ordered. A record counts if its budget period (RePORTER `budget_start` to
     `budget_end`, inclusive) contains a qualifying order date. For a grant held by several users,
     the orders of all of them count, and each award record is counted once however many orders
     fall in it. Supplements and other records that share the budget period are counted too.
     Example: a user who ordered once, in March 2024, on a 5-year grant whose budget years run
     August to July adds that grant's award for the budget year August 2023 to July 2024 only. A
     grant's budget year rarely matches the NIH fiscal year (October to September), so the award
     counted can be one of an earlier NIH fiscal year, also one before the window; `fiscal_years_counted`
     and `by_fiscal_year` list each award under its own fiscal year.
     A record without budget dates in RePORTER falls back to its NIH fiscal year: it counts if its
     fiscal year is that of an order date no dated record covers (`records_matched_by_fiscal_year_fallback`
     in `summary.json`). An order inside the project period but in no budget period (a no-cost
     extension) adds $0: the grant stays in the list with $0, `grants_with_dollars_counted` says
     how many had dollars, and `grants_in_no_cost_extension_when_used` how many had none.
   - `whole_grant` (widest): every award record of the grant, in all fiscal years. The PI search
     only returns the records of the grant's current project period (each record carries the end
     date of its own period), so the skill fetches the rest by core project number, one request per
     50 grants. RePORTER award data begins in NIH FY1985: older years are not counted, and
     `earliest_fiscal_year_counted` shows how far back the run reached.
   - `window_years`: award records in the NIH fiscal years with the same numbers as the window's UC
     fiscal years. The window's UC FY2024-2026 is reported as NIH FY2024-2026 (Oct 2023 to Sep 2026).
   Award amounts are total cost as RePORTER records them. Nothing is annualized.
5. **Latest-year award sum.** Each grant's most recent annual award, summed: a one-year run rate,
   not a total.
6. **Active at window end / active today.** Counted grants whose project end date is on or after the
   window end (or, with `--current`, today).

Breakdowns (institute, activity code, fiscal year, college, affiliation) split the same grants and
dollars; each adds back to the total. "Top-10 share" is the share of dollars in the ten largest
grants.

## Grants linked to core papers

The PMIDs of the core's papers are sent to NIH RePORTER's publication search, which returns the
grants each paper cites (as reported by investigators). Those grants form a **second, separate measure**.
There are no order dates for a paper-linked grant, so the active-when-used rule and the dollar
choice do not apply. Paper-linked dollars always use the window's NIH fiscal years
(`window_years`), and every table, figure and fact says so. It overlaps the first (the overlap is
reported as `also_held_by_users`). **The two measures are never added together**, in any table or
figure.

## NSF (optional, `--nsf`)

NSF Award Search by PI name and institution, same strict match. The same fixed rule applies: an
award counts only if it was active (start date to expiration date) on a date its holder ordered.
NSF gives one obligated total per award, not per year, so NSF dollars are always the whole award
obligated to date. Kept apart from NIH.

## Wording

Say the grants are **held by** investigators who used the core. Do not say the core supported,
enabled or generated them: the numbers show who uses the core, not what the core caused.

## What is not counted

Other federal agencies (DoD, DOE, USDA, NASA…), state, foundation and industry funding; PIs whose
PPMS name differs from their NIH name; and name matches at an unconfirmed institution.

## Outreach list (`prospects`, `emails`, `mailmerge`)

1. **Candidates.** Active NIH projects (configured activity codes, at least
   `min_months_remaining` left) whose title, terms or abstract match a `search_terms` key, in the
   chosen scope. Searched state by state because RePORTER limits result paging.
2. **Exclusions.** Existing clients (anyone who ever ordered, as PI or submitting user) are removed
   when last and first name match; a last-name-plus-initial match is kept but flagged. Core staff
   and `exclude_pis` are removed.
3. **Score.** Two parts, each turned into a percentile rank among the candidates:
   - keyword score: the weighted count of `search_terms` in the PI's project text;
   - similarity: TF-IDF cosine similarity between the PI's project text and the core's own papers
     (titles and abstracts from Europe PMC).
   `relevance_score = 0.5 × keyword percentile + 0.5 × similarity percentile` (keyword percentile
   alone if the core has no papers). PIs below `min_score` are dropped.
4. **Tiers.** A: home system (awardee matches `tier_a_patterns`, the UC campuses and the two
   national labs by default). B: in `region_states` and `region_zip_range`. C: the rest of the
   country, top `top_n_us` only.
5. **Fit review.** Optional batches for a reviewer (Claude) to mark keep / deprioritize / exclude,
   with a pitch angle and suggested services. Verdicts are kept across runs.
6. **Emails** come only from the PI's own author affiliations in Europe PMC (last five years),
   never guessed. Confidence: **high** if the address contains the PI's name; **medium** if it is in
   the PI's own affiliation line but does not contain the name; **low** if its domain does not fit
   the PI's current institution (kept for review, never put in the mail merge).
7. **Mail merge** drafts one message per prospect. Rows marked exclude, with no or low-confidence
   email, or duplicate addresses are left out. Nothing is sent.
