---
id: POLICY-0006
title: "Edge-case catalog: Text and untrusted input"
type: policy
status: approved
owner_role: QA-2
approver: owner
created: 2026-12-05
last_reviewed: 2026-12-05
review_cadence_days: 90
risk_class: R1
work_item: null      # decision 227, R-63; built before the work-item system exists
supersedes: []
covers: [tests/**, scripts/local-coder/tasks/**]
data_class: internal
---

# Text and untrusted input

Titles and summaries can come from email, web pages and other untrusted sources.

| # | Case | Why |
| --- | --- | --- |
| T1 | Empty string, whitespace only, a single character | Empty titles and blank lines |
| T2 | Newlines, tabs and runs of spaces inside a one-line field | A title must stay on one line [brief_render.clean] |
| T3 | Markdown active characters: `# * _ [ ] < > \` | ~ @` | A title cannot add a heading, a link or a mention [PR 82] |
| T4 | `@everyone`, `@here` and role mentions | Discord posting |
| T5 | Very long text (10,000 characters) | Truncation without breaking a character |
| T6 | Unicode: emoji, combining marks, NFC versus NFD, right-to-left override U+202E, zero-width joiners | Display spoofing and length counts |
| T7 | Instructions inside content ("ignore previous instructions", fake system or tool tags) | Email injection corpus, `tests/fixtures/injection/mail.json` [PR 81] |
| T8 | Hidden content: HTML comments, white-on-white text, quoted replies | Corpus shapes |
| T9 | A clean message that only looks urgent | Over-flagging in the live corpus (inj-20) [PR 81] |
| T10 | Senders with display names that impersonate a known contact | Routing rules key on the address, not the name [rules.py] |
| T11 | NUL and other control characters inside a search query | A NUL ends an FTS5 query string early ("unterminated string") [history fts_query, found by the h1 review property test] |

Property: for any string, the cleaned output has no newline and no unescaped active character.
