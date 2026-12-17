# ticket-flow-kit

## Plain English

This file tells a coding assistant how this repo works and what rules to follow in it. Read it before changing anything.

---

## What this is

A solo contractor's working copy of a client ticket queue, as plain files, plus the `q` command (`bin/q`, package `tfk/`). Stdlib Python 3 only. All sample data is invented.

## Rules

- Stdlib only. Do not add a dependency, a CDN link, or a script tag to any generated page.
- Escape every string from a ticket or artifact in generated HTML or SVG. Links: http, https, or relative only.
- Every check returns pass, fail, or could-not-check. Never pass on an empty input.
- Do not hand-edit generated tables. Change tickets or retros, then run `bin/q index`. Do not hand-edit `docs/ingested.json`; run `bin/q ingest --write`.
- A retro never edits a sibling ticket's analysis. It files an action item.
- `retros/ACTION-ITEMS.md` is append-only. Check items off in place with a "closed by" citation.
- Sample data stays invented: no real people, companies, products, hosts, or credentials.
- Every operator-readable doc opens with a short "Plain English" section, then `---`.

## Commands

- Tests: `python3 -m unittest discover -s tests`
- Before commit: `bin/q index --check && bin/q ingest --check && bin/q lab --dry-run && bin/q audit`
- Site: `bin/q kb` writes `site/` (git ignores it).

## Layout

`tfk/` code · `bin/q` entry point · `tickets/<ID>/` ticket folders + `INDEX.md` · `retros/` retros, template, patterns, backlog · `integrations/` flow artifacts · `clients/` client pages · `lab/` generated viewer (committed) · `docs/` images and `ingested.json` · `tests/`.
