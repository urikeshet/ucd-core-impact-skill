# Getting started with ucd-core-impact

A step-by-step guide for UC Davis core directors and managers who have not used a Claude skill
before. Plan on about an hour of your own time for the first run, spread over an afternoon
(the online lookups run in the background).

## What a skill is

A skill is a folder of instructions and scripts that Claude reads when your request matches it.
You talk to Claude in plain English ("report the NIH grants held by our users"); Claude runs the
scripts on your computer, stops to ask you whenever a choice is yours, and explains each number.
You never need to type a command yourself, though every command is listed in the README if you
want to.

## What you need

- **Claude Code**: the Claude desktop app (Code tab) or Claude Code in a terminal. Your UC Davis
  Claude account works.
- **Python 3.10 or newer.** Check with `python --version`. The packages the skill needs install
  themselves on first run.
- **git** (optional; makes updating easy). Without it, use the zip download below.
- **ucd-core-financials**, Brett Phinney's skill. This skill reads what that one leaves in your
  core's folder (orders, affiliations, the publications check).
- **A PPMS Order details export** for your core, covering the years you want to report. You log
  in to PPMS and download it; Claude never types your password.

## Step 1. Install both skills

![The repository on GitHub](images/01_github_repo.png)

**Easiest: ask Claude.** In a new Claude Code session, type:

> Install the skills from https://github.com/bsphinney/ucd-core-financials-skill and
> https://github.com/urikeshet/ucd-core-impact-skill into my Claude skills folder.

Claude asks before running anything. Approve the `git clone` commands.

**Or do it yourself** (PowerShell on Windows, Terminal on a Mac):

```
git clone https://github.com/bsphinney/ucd-core-financials-skill ~/.claude/skills/ucd-core-financials
git clone https://github.com/urikeshet/ucd-core-impact-skill ~/.claude/skills/ucd-core-impact
```

![Install section of the README](images/02_github_readme_install.png)

**Without git:** open the [latest release](https://github.com/urikeshet/ucd-core-impact-skill/releases/latest),
download `ucd-core-impact.zip`, and unzip it into the `.claude/skills` folder in your home folder
(`C:\Users\<you>\.claude\skills\` on Windows, `~/.claude/skills/` on a Mac). It holds one folder,
`ucd-core-impact`. Do the same with Brett's release.

![The release page with the zip](images/03_github_release.png)

Then **start a new session**: skills are loaded when a session starts.

To check it worked, ask: *"Which skills do you have for UC Davis cores?"* Claude should name both.

## Step 2. Try it on the example core (5 minutes, optional)

The skill ships with a made-up "Example Imaging Core". Ask:

> Use ucd-core-impact on its sample data and show me the figures.

Claude runs `sample_data/generate.py --demo` and `run.py report`, and shows figures like this one.
Nothing goes online and no real names are involved.

![Example figure from the sample core](images/example_nih_dollars_by_institute.png)

## Step 3. Prepare your core's folder with ucd-core-financials

Make one folder for your core somewhere backed up (OneDrive is fine), for example
`Documents\Cores\Imaging`. Put the PPMS Order details export in it. Then ask:

> Use ucd-core-financials to set up my core folder `Documents\Cores\Imaging` and build it.

Claude reads your core's website, proposes settings, asks you to confirm customer affiliations in
short batches, and builds. You do not need the Aggie Enterprise reports for this skill; the PPMS
export is enough.

For the paper-linked grants and the outreach list, also run its publications check (15 to 30
minutes, online):

> Run the publications check for my core.

## Step 4. Ask for your grant numbers

> Use ucd-core-impact on `Documents\Cores\Imaging`. Report the NIH grants held by our users.

Claude first tells you what leaves your computer (PI names go to NIH RePORTER; nothing about
billing) and asks once. Then it asks, in one message:

| Question | What to answer |
|---|---|
| Which window? | Any range: "the last 5 fiscal years", exact dates, or "currently". |
| Whose grants to leave out? | Usually the core's director or faculty lead, as written in PPMS. |
| Internal billing lines? | Staff or core accounts that order on behalf of PIs. |
| The core's own grants? | Instrument (S10) or center awards. |
| Which grant dollars to count? | Claude explains three choices. `ordered_years` (the default) is the strictest: only the grant's budget year in which the holder used the core. |

Next it asks you to confirm the institution of external users, about 20 at a time. Users at UC
Davis are confirmed automatically.

The grant lookup runs in the background: about one second per PI, so 300 PIs take 5 to 15
minutes. Claude then checks the results with you (names that matched someone else, PIs who moved)
before reporting.

## Step 5. Read the results

Everything is written under `out/impact/` in your core's folder:

| File | What it is | Share it? |
|---|---|---|
| `share/*.png`, `*.svg` | Figures: by NIH institute, by fiscal year, by activity code, held vs paper-linked | Yes. Aggregates only, no names |
| `share/impact_figures.pptx` | The same figures as PowerPoint charts you can restyle, recolour and edit | Yes |
| `summary.json`, `impact_facts.json` | Every headline number with its definition | Yes |
| `internal/impact.xlsx` | Every grant and PI behind the numbers | No. Keep inside the core |
| `outreach/*.xlsx` | Prospect list and draft emails, as Excel workbooks with filters | No. Keep inside the core |

**Say it right.** The grants are *held by investigators who used the core*. The skill does not
show that the core supported or produced that funding, and the wording rules in the skill keep
it that way. Grants *cited by papers that name the core* are the stronger link and the smaller
number. The two are never added together.

## Step 6. Outreach list (optional)

> Build an outreach list for UC campuses.

1. **Search terms.** Claude proposes terms from your services and your users' papers. Delete
   anything too broad, add what is missing.
2. **Services.** Claude proposes a one-line list of your services from your website. Edit it.
3. **Find and rank.** NIH-funded investigators who are not yet users, ranked against your core's
   papers. Start with `campus` or `uc`; nationwide is much larger.
4. **Fit review.** Claude has reviewer agents read each prospect's grant abstracts against your
   services: keep, deprioritize or exclude. If a reviewer is stopped by a model safeguard, that
   batch is left unreviewed and Claude tells you; you can review it later in a new session.
5. **Emails.** Looked up from published papers (Europe PMC), rated high, medium or low. Slow:
   about an hour per 150 prospects, so the kept ones go first.
6. **Drafts.** Give Claude your name, title and reply-to address. It writes one draft per
   prospect to `outreach/outreach_mailmerge.csv` (and `.xlsx`).

**The skill never sends email.** Read every draft, check that the paper it mentions fits, and
send the ones you want from your own mail program.

## How long it takes

| Step | Time |
|---|---|
| Install | 5 minutes |
| ucd-core-financials setup and build | 20 to 40 minutes, mostly confirming affiliations |
| Publications check | 15 to 30 minutes, background |
| Grants lookup | 5 to 15 minutes per 300 PIs, background |
| Outreach search (UC campuses) | a few minutes |
| Fit review | about 5 to 10 minutes |
| Email lookup | about an hour per 150 prospects, background |

Lookups are cached for the calendar month, so a rerun the same month is fast.

## Updating

Ask Claude *"Update the ucd-core-impact skill"*, or run
`git -C ~/.claude/skills/ucd-core-impact pull`, then start a new session. Zip installs: download
the new release and replace the folder. Update ucd-core-financials the same way; the two are
separate and do not update each other.

## Troubleshooting

| What you see | What to do |
|---|---|
| Claude does not mention the skill | Start a new session; check the folder is `~/.claude/skills/ucd-core-impact` with `SKILL.md` directly inside it. |
| Claude says the orders are missing | Run ucd-core-financials `build` on the folder first. |
| A known grant is missing | Check the PI's institution in `institutions.csv` and the review file; names that differ between PPMS and NIH are missed. Counts are a floor. |
| Some grants show $0 | Under `ordered_years`, an order after the last funded budget year (a no-cost extension) adds no dollars; the grant still counts. |
| A fit-review batch was stopped | Leave it; the prospects stay on the list as "not reviewed". Review it in a new session. |
| Email lookup is slow | Expected. It runs in the background; you can stop it and use the kept prospects. |
| Network errors | The skill needs to reach NIH RePORTER, NSF and Europe PMC. Try again off VPN or later. |

Questions or problems: open an issue on
[GitHub](https://github.com/urikeshet/ucd-core-impact-skill/issues).
