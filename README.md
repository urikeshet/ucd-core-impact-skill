# ucd-core-impact

A Claude skill for UC Davis core facilities. It answers two questions:

1. **Which NIH (and NSF) grants are held by the people who use our core?** Numbers, figures and a
   workbook you can put in a merit review, an annual report, or an S10 / RCCI application.
2. **Who else should know about us?** A ranked list of NIH-funded investigators who are not yet
   users and whose work looks like the work your core already does, with contact emails and
   draft messages for you to review and send yourself.

It is a companion to [ucd-core-financials](https://github.com/bsphinney/ucd-core-financials-skill).
Run that first: this skill reads what it leaves in your core's folder (orders, affiliations and the
publications check). If you have not used it, a PPMS **Overall core usage report** export in the
folder works as a fallback for the grants part.

## Install

New to Claude skills? Follow the step-by-step [getting started guide](docs/getting-started.md).

Install [ucd-core-financials](https://github.com/bsphinney/ucd-core-financials-skill) first; this
skill reads its outputs.

- **Claude Code (desktop app or terminal):**
  `git clone https://github.com/urikeshet/ucd-core-impact-skill ~/.claude/skills/ucd-core-impact`,
  then start a new session. To update later: `git -C ~/.claude/skills/ucd-core-impact pull`.
- **Without git:** download `ucd-core-impact.zip` from the
  [latest release](https://github.com/urikeshet/ucd-core-impact-skill/releases/latest) and unzip it
  into `~/.claude/skills/` (it holds one folder, `ucd-core-impact`).
- **claude.ai:** upload the same zip in Settings → Capabilities → Skills. The grant and outreach
  steps go online (NIH RePORTER, NSF, Europe PMC), so the sandbox needs internet access.

Python 3.10+; missing packages (pandas, openpyxl, requests, PyYAML, matplotlib, scikit-learn)
install themselves on first run.

## Start

Ask Claude something like:

> Use ucd-core-impact on my core folder `~/Cores/Imaging`. Report the NIH grants held by our users
> for the last three fiscal years, then build an outreach list for UC campuses.

Claude runs the steps below, stops where you need to confirm something (institutions, search
terms, the outreach list), and explains each number.

## Commands

All take the core's folder: `python run.py <command> <folder>`. `--start` / `--end` override the
window, or `--years N` for the last N complete UC fiscal years (default: three); `--refresh` ignores this month's cache.

| Command | What it does |
|---|---|
| `init` | Writes `impact-config.yaml` next to `core-config.yaml` (never overwrites). |
| `institutions` | Proposes each PI's institution in `institutions.csv`. You confirm the rows. |
| `grants [--nsf] [--current] [--dollars ...]` | NIH grants held by core users, and grants linked to core papers. `--nsf` adds NSF awards; `--current` adds grants active today; `--dollars ordered_years\|whole_grant\|window_years` picks which dollars count (overrides `grant_dollars`). |
| `report` | Figures, editable PowerPoint charts and `impact.xlsx` from the last `grants` run. Offline. |
| `prospects [--scope campus\|uc\|region\|us]` | NIH-funded PIs who are not yet users, ranked against the core's papers. |
| `emails` | Looks up contact emails for the prospect list. |
| `mailmerge` | Drafts one message per prospect. Nothing is sent. |

Try it without your own data:

```
python sample_data/generate.py --demo
python run.py report sample_data/example_core
```

## Outputs

Everything goes under `<core folder>/out/impact/`:

- `summary.json`: every headline number.
- `share/`: figures (PNG and SVG), `impact_figures.pptx` (the same figures as native PowerPoint charts you
  can restyle and edit) and `figure_data.json`. Aggregates only, no names: safe to share.
- `internal/`: `impact.xlsx` and the CSVs behind it. Names PIs; keep it internal.
- `outreach/`: `outreach_targets.xlsx`, the mail-merge file and drafts. Internal.

## Privacy

What leaves your computer, and nothing else:

- PI names (and institutions) to **NIH RePORTER**, and with `--nsf` to the **NSF Award Search** API.
- PMIDs of your core's papers to **NIH RePORTER**, to find the grants they cite.
- Prospect names and NIH search terms to NIH RePORTER and **Europe PMC** (papers and emails).

Billing amounts, accounts and usage never leave the machine. Requests carry a generic User-Agent
with no email address. Lookups are cached in `out/impact/cache/` for the calendar month. The skill
**never sends email**: it writes drafts for you to send from your own mail client.

## How grants are counted

A grant counts only if it was active on a day its holder used the core. That rule is fixed. You
choose which of the grant's dollars to count, in `grant_dollars` (or `--dollars`). Say a user ordered
once, in 2024, and holds a 5-year grant:

- `ordered_years` counts the grant's budget year in which they used the core: the award whose budget
  period contains the order date. The strictest, and the default. An order after the last funded
  budget year (a no-cost extension) adds no dollars; the grant still counts.
- `whole_grant` counts all five years. The widest. NIH RePORTER award data begins in fiscal year 1985.
- `window_years` counts the grant's years inside the reporting window.

The number of grants is the same under all three. Grants linked to core papers have no order dates,
so their dollars always use the window's fiscal years. NSF reports the whole award.

## Limits

- Counts are a floor. A grant counts only when the PI's name *and* institution match the NIH
  record, and the grant was active when the PI used the core, so PIs whose names differ between
  PPMS and NIH are missed.
- NIH and NSF only. Other federal, state, foundation and industry funding is not looked up.
- "Held by" means the grant is held by someone who used the core. It does not mean the core
  supported, enabled or generated that grant; please keep that wording.
- Grants linked to core papers depend on investigators reporting their papers to NIH.
- Outreach ranking is a guide for a person to review, not a verdict.

See `reference/method.md` for how each number is calculated and `reference/config.md` for every
setting.

## Credit and licence

Built on the conventions and outputs of
[ucd-core-financials](https://github.com/bsphinney/ucd-core-financials-skill) (MIT). MIT licence,
see `LICENSE`.
