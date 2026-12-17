# Glossary

## Plain English

Each term this repo uses is defined here once. Other files link to these entries instead of explaining the term again.

---

## Ticket

One piece of client work, kept as a folder in `tickets/<ID>/`: `ticket.md` (what was asked, the work, a state history table), `analysis.md` (the dated reasoning trail), and `sources/` (artifacts and scripts). The client's own tracker stays the official record; this is your working copy.

## Retro

A short note in `retros/<ID>.md`, written the day a ticket closes. Its `lesson:` line and `patterns:` list feed the ticket index. See [retros/README.md](retros/README.md).

## Pattern

A kind of problem named by a person in a retro, because it showed up before and will again. Described in [retros/PATTERNS.md](retros/PATTERNS.md).

## Shape

A run of flow steps, with their error policies, that `q shapes` finds in two or more artifacts. Found by the machine, not named by a person.

## Action item

A follow-up a retro files in [retros/ACTION-ITEMS.md](retros/ACTION-ITEMS.md), tagged with the ticket it applies to. Checked off in place, never deleted.

## Artifact

A JSON file in `integrations/` that describes one integration flow: its steps, their actions, their links, and their error policies.

## Reference

A `{{step_id.field}}` placeholder inside a text field of an artifact. At run time it becomes a value from an earlier step.

## Declared, observed, derived

The three kinds of fact `q ingest` records. Declared: a file says so. Observed: a ticket recorded it happening. Derived: computed from other facts.

## Cycle time

Days from a ticket's first state history row to its last `done` row. A reopened ticket counts to the day it closed for good. A done ticket with no `done` row uses its `closed:` date.

## Due-date adherence

Whether a ticket reached `done` (its last `done` row, as for cycle time) on or before its `due:` date.

## Three-state result

Every check answers pass, fail, or could-not-check. A check with nothing to look at says could-not-check, never pass.
