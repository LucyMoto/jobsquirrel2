# Configuration and document checks

<div align="center"><sub><a href="../README.md">Jobsquirrel</a> · <a href="README.md">Docs</a></sub></div>


Everything that describes the candidate lives in `config/` and is git-ignored.
The code carries no candidate's details: an unconfigured install uses the
`*.example.*` files, which keep the original repository's rules.

| File | Holds | Committed? |
|---|---|---|
| `profile.md` | identity, eligibility answers, availability, pay, accuracy rules | no |
| `cv.json` | the facts of the CV and their wording (see below) | no |
| `matching.json` | role families, synonyms, eligibility, CV page rules, API budget | no |
| `archetypes.json` | role-family CV templates | no |
| `canonical-facts.json` | exact wordings and forbidden phrases enforced by the gate | no |
| `cover-letter.md` | optional: the candidate's own letter guide (else [COVER-LETTER.md](COVER-LETTER.md)) | no |
| `cv-guide.md` | optional: the candidate's own CV guide (else [CV-CONTENT.md](CV-CONTENT.md)) | no |

`python3 tools/init_config.py --check` validates all of them. Once `profile.md`
names a real candidate, a valid `matching.json` is required: the example rules
are never substituted silently.

## `matching.json`

- `alignment`: role families, their must-have terms, which families may cross
  over (`accept`), title rules and exclusions used by `check_alignment.py`.
- `synonyms`: groups of equivalent terms, across languages
  (`["forecasting", "previsioni"]`). The fit report treats a group as one skill.
- `seniority`: queue order (`most_senior_first` or `file`) and rank weights.
- `cv`:
  - `min_pages` / `max_pages`: the page limits.
  - `min_fill`, `light_last_page` (`fail` | `info`): how full the last page must be.
  - `body_pt` / `min_body_pt`: the font sizes.
  - `advisory`: optional content targets, which only warn.
  - `deliver_pdf` (default `true`): `false` delivers only the `.docx`. The PDF is
    then rendered to `state/pdf-check/` solely for the page and readability checks.
- `engagements`: accepted engagement types (`fulltime`, `contract`, `freelance`, `part-time`).
- `eligibility` (or `null`): where the candidate can work.
  - `onsite_ok`, `other_places`: accepted on-site places, and places that are not.
  - `remote_terms`, `onsite_terms`: words that mark a role as remote or on-site.
  - `remote_ok`: regexes for remote wording that allows the candidate's location.
  - `residence_required`, `cross_border_restricted`: regexes for blocking conditions.
  - `authorisation_ok`, `authorisation_excluded`, `language_required_excluded`: regexes for
    work authorisation and language requirements.
  - Engagement types are checked against the top-level `engagements` list. Other keys,
    for example `based_in`, are notes for the agent and are not read by the code.
- `api_budget_usd`, `prices_usd_per_mtok`: the GraphRAG spend limit (`tools/api_budget.py`).

## `cv.json` (schema 2)

```json
{"schema": 2, "name": "...", "profile": {"en": "...", "it": "..."},
 "facts": {
   "experience":   [{"id": "acme", "employer": "Acme", "relationship": "employee",
                     "title": {"en": "...", "it": "..."}, "dates": "2019 - 2023",
                     "location": {"en": "...", "it": "..."}, "achievements": ["acme-cost"]}],
   "achievements": [{"id": "acme-cost", "entry": "acme", "quantities": ["12%"],
                     "evidence": "verified", "source": "CV#Experience"}],
   "projects": [], "qualifications": [], "languages": [], "leadership": [],
   "skills": [{"name": "SQL", "evidence": ["professional"], "production": true, "sources": []}],
   "known_gaps": []},
 "wording": {"acme-cost": {"en": "...", "it": "...", "translated": true}}}
```

- **`relationship`**: one of `employee`, `freelance`, `contractor` or `volunteer`.
  Freelance work is never described as employment.
- **`entry`**: every achievement names the role or project it belongs to. Validation fails without it.
- **`evidence`**: `verified` or `estimated`. An estimated figure must keep "estimated" or "stimata" in its wording.
- **Qualification `kind`**: one of `degree`, `university_qualification`, `training` or `certificate`.
  - Degrees appear under Education; the other kinds under Training and certifications.
  - `"default": false` on a qualification or language keeps it out of the default CV.
    A tailored pack may still cite it when it is relevant.
- **`known_gaps`**: things the candidate does not have. An advert that requires one is reported as a confirmed gap.
- **`wording`**: the agent may select, shorten and translate. Quantities, dates,
  qualifications, relationships and qualifiers stay as recorded.

## Optional `profile.md` keys

- `file name prefix`: names the generated files (e.g. `SURNAME_First`). The default is `First_Last`.
  Accents are folded and only letters, digits, `_` and `-` are kept, so the name is always a safe file name.
- `citizenship / permits (it)`: the Italian wording of the right to work, used in Italian letters.
- `letter closing note (en)` / `(it)`: the candidate's own closing sentence for letters to an employer in Italy.
  - The letter sets this with `"employer_in_italy"` (see [COVER-LETTER.md](COVER-LETTER.md)).
  - If the note states availability, the practical paragraph leaves availability out.
  - Keep the note consistent with `earliest start`.

## The checks every application passes

1. **Fit report** (`tools/fit_report.py`, written by `prepare_role.py` to `state/fit/<key>.json` and the brief):
   - **Technical** fit is Strong, Partial or Weak. Each requirement's evidence is `professional`,
     `project`, `training`, `transferable`, `undocumented` or `confirmed_gap`.
   - **Professional** fit is Strong, Partial or Weak, mapped from the advert's responsibilities.
   - **Eligibility** is Eligible, Ineligible or Unknown. Location, residence, work
     authorisation, cross-border rules, engagement and language are each reported separately.
   - There is no weighted score. `prepare_role.py` exits 4 (record CLOSED) when the
     candidate is ineligible, and 5 (record BLOCKED) when eligibility is unknown;
     `--eligibility-override "<what the human confirmed>"` records a confirmed exception.
2. **Claims** (`tools/claims.py`): every CV claim cites fact ids, and its numbers, dates
   and relationships must come from those facts. Equivalent figures are accepted,
   for example 120 → 15 as "87.5% reduction".
3. **Page rules** (`tools/cv_fill.py`): the page limits from `matching.json`.
4. **Readability** (`tools/check_readability.py`): the DOCX and PDF text both carry every
   heading, employer, date and bullet of the pack, in the same order, and nothing forbidden.
5. **Pre-submit gate** (`tools/check_documents.py --record`): letter prose, repeated
   phrases, canonical wording, ATS keyword coverage; it writes the receipt that
   `record_submission.py` requires.

`tools/finalise_docs.py` runs them in that order.

## Languages

CVs and letters are written in English or Italian, following the advert
(`i18n.detect_lang`; override with the pack's `"lang"`). Section headings,
salutations, closings, dates and the gates' present-tense and letter-request
rules follow the language (`tools/i18n.py`).

Italian is also recognised in application e-mail (confirmation, interview, rejection,
verification), in the scam signals and in the letter's repetition checks. Job-alert
parsing (`tools/discover.py`) still reads English LinkedIn alerts only.

## Google permissions

`config/google.json` with `"readonly": true` requests `gmail.readonly` only. Sending mail
and the calendar are then impossible. Changing it needs a new authorisation
(`tools/gmail_readonly.py --auth`).

## Windows

- Use Git Bash for the shell tools. `tools/pyenv.sh` finds `.venv\Scripts\python.exe`,
  and `tools/compat/python3` stands in for `python3` when no real one is installed.
- Create the venv with `py -3.13 -m venv .venv` (GraphRAG needs Python 3.11–3.13).
- LibreOffice and Poppler are found in `Program Files`. Otherwise set `SOFFICE_BIN` or
  `POPPLER_BIN` (`tools/sysbin.py`).
- Start the dashboard from PowerShell or Git Bash: `.venv\Scripts\python.exe tools\dashboard.py --open`.
  It finds Git Bash in `Program Files\Git`; otherwise set `GIT_BASH` to `bash.exe`.
- Batch preparation: `REVIEW=1 bash tools/run_queue.sh` in Git Bash, or **Prepare** in the
  dashboard. It needs an agent CLI (for example Claude Code) and runs one role at a time.
- Automatic submission is not available: the runner and the dashboard refuse it. Open the
  apply page and submit the prepared documents yourself.
- Tasks run in Windows job objects (`tools/winproc.py`), so Stop and the time limit end
  everything a task started. After a dashboard restart, Stop no longer reaches earlier tasks.
- The POSIX runner tests are skipped; `tests/test_run_queue_windows.py` covers Windows.
- `.gitattributes` keeps shell scripts LF, so bash runs them after a Windows checkout.
