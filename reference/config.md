# impact-config.yaml

One file per core, in the core's folder next to ucd-core-financials' `core-config.yaml`.
`python run.py init <folder>` writes it with values taken from `core-config.yaml`; edit and re-run.
Nothing in it is sent anywhere. `core-config.yaml` is read, never written.

## Core

| Key | Default | Meaning |
|---|---|---|
| `core_name` | from `core-config.yaml` | Full name, used in figure subtitles and drafts. |
| `short_name` | from `core-config.yaml` | Short name, used as `{core_short}` in the email subject. |
| `home_institution` | `University of California Davis` | How the home campus is matched against NIH awardee names. Also decides who counts as a home-campus user in the college figure. |

## Window

| Key | Default | Meaning |
|---|---|---|
| `window.start` | empty | First day of usage counted, e.g. `2023-07-01`. |
| `window.end` | empty | Last day, e.g. `2026-06-30`. |
| `window.years` | empty | Instead of dates: the last N complete UC fiscal years, e.g. `5`. |

Empty means the last three complete UC fiscal years (1 July – 30 June). `--start` / `--end` on the
command line override both, and `--years N` replaces the configured window. The window picks which orders are looked at. Under
`grant_dollars: window_years` (and always for paper-linked grants), NIH dollars are summed for the NIH
fiscal years with the same numbers as the window's UC fiscal years (UC FY2026 = Jul 2025 to Jun 2026;
NIH FY2026 = Oct 2025 to Sep 2026).

## Grant dollars

| Key | Default | Meaning |
|---|---|---|
| `grant_dollars` | `ordered_years` | Which NIH dollars count for a grant held by a core user. `ordered_years`: only the grant's budget year(s) in which the holder ordered, i.e. the award records whose budget period contains an order date (strictest). `whole_grant`: every fiscal year of the grant, back to FY1985 where RePORTER's award data begins (widest). `window_years`: the NIH fiscal years matching the window. `--dollars` on the `grants` command overrides it for one run. |

One rule does not change: a grant counts only if it was active on a date its holder ordered from
the core inside the window. The choice changes the dollars, never the grant count. Paper-linked
grants always use `window_years` (they have no order dates), and NSF always reports the whole award.

## Who and what is counted

| Key | Default | Meaning |
|---|---|---|
| `exclude_pis` | `[]` | PIs whose grants are not "user" grants: the core's director or faculty lead. Written as in PPMS, `"Lastname, Firstname"`. |
| `aliases` | `{}` | Internal billing lines mapped to the real PI: `"Core Account Name": "Lastname, Firstname"`. |
| `own_grants` | `[]` | The core's own grants by core project number (e.g. an S10 or P30 core). Never counted. Spaces and case are ignored. |
| `core_staff` | `core-config.yaml` → `publications.core_staff` | Core staff, removed from the prospect list. |

## `prospects:` (outreach list)

| Key | Default | Meaning |
|---|---|---|
| `scope` | `uc` | Where to look: `campus` (home institution only), `uc` (California, UC system in tier A), `region` (`region_states`), `us` (whole country). `--scope` overrides. |
| `search_terms` | technique terms from `core-config.yaml`, weight 2 | `term: weight`. Used for the NIH RePORTER text search and for the keyword score. Confirm these before running: they decide who is found. |
| `activity_codes` | R01, R21, R03, R35, R37, R61, R33, R56, U01, U19, UG3, UH3, P01, P30, P50, DP1, DP2, DP5, K08, K23, K01, K99, R00, RF1 | NIH activity codes searched. |
| `min_months_remaining` | `12` | Only projects with at least this long left to run. |
| `region_states` | `[CA]` | States in tier B (and the `region` scope). |
| `region_zip_range` | `[93900, 96199]` | ZIP range for tier B (Northern California). Remove to use whole states. |
| `top_n_us` | `200` | Tier C (national) keeps only this many top-scoring PIs. |
| `min_score` | `0.70` | Relevance floor (0–1). Below it a PI is left off the list. |
| `papers_per_pi` | `3` | How many of the prospect's papers to cite in the draft, picked by similarity to the core's papers. |
| `include_sbir` | `false` | Also list SBIR/STTR (small business) awards, on a separate sheet. |
| `services` | `[]` | What the core offers, one line per service: "Name: what it measures, sample types". The fit reviewer judges against this list; while it is empty (and core-config.yaml has no `services`), `prospects` writes no fit-review batches. |

Advanced keys the prospects step also understands (not in the template; add them if needed):
`home_state`, `tier_a_patterns` (awardee-name fragments for tier A, default UC campuses and the two
national labs), `paper_min_similarity`, `sbir_activity_codes`, `sbir_min_months_remaining`,
`exclude_staff_papers`, `technique_terms`, `review_batch_size`, `email_domain_hints`,
`multi_component_codes` (center/program codes whose components titled "Core ..." are excluded as other
cores, default P01, P20, P2C, P30, P40, P41, P50, P51, P60, U19, U24, U41, U42, U54, UC7, UG4, S10, G20,
R24, U2C) and `resource_codes` (resource/infrastructure codes excluded unless the contact PI also holds a
research grant on the list, default S10, S15, P30, U24, P2C, G20, P40, P41, P51, U42, UG4, U2C, C06).
Excluded grants are listed with the reason on the workbook's `Excluded_core_grants` sheet.

## `mail:` (drafts only)

This skill never sends email. These fill in the drafts written by `mailmerge`.

| Key | Meaning |
|---|---|
| `sender_name`, `sender_title` | Signature. `mailmerge` will not draft without a sender name and reply-to. |
| `reply_to` | Address replies should go to. |
| `website` | Link in the signature. |
| `subject` | Subject template. `{core_short}` and `{topic}` (a short form of the prospect's grant title) are filled in. |
| `rates_note.uc`, `.academic`, `.industry` | Optional one sentence about rates for each kind of recipient. |

## Side files in the core folder

| File | Written by | Meaning |
|---|---|---|
| `institutions.csv` | `institutions` (you confirm) | `group, institution, source, confirmed`. Only rows with `confirmed = Y` count toward grants at another institution. Rows you type yourself are kept. |
| `affiliations.csv` | ucd-core-financials | `group, affiliation, college, department, ...`. Read for colleges. |
