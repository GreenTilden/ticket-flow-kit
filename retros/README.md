# Retros

## Plain English

A retro is a short note you write the day you close a ticket. It records what the ticket taught you, so the next ticket starts with that knowledge instead of relying on memory. Each retro names the patterns it showed and files follow-up work as action items.

---

## The ritual

1. Close the ticket with `q close <ID>`. It refuses until "How I verified" is written.
2. Run `q retro <ID>`. It copies [TEMPLATE.md](TEMPLATE.md) to `retros/<ID>.md`.
3. Write the one-line `lesson:` and list any `patterns:` at the top. Fill in each section.
4. For a new pattern, add a `## name` section to [PATTERNS.md](PATTERNS.md) with a short write-up.
5. Append follow-up work to [ACTION-ITEMS.md](ACTION-ITEMS.md), tagged with the ticket it applies to.
6. Read the open backlog. Check off anything this ticket closed, citing this retro.
7. Run `q index`, then `q audit`. Commit the ticket, the retro, and the refreshed tables together.

## One rule: a retro never edits a sibling ticket

A retro often learns something about another ticket. It does not go and change that ticket's analysis. It files an action item against that ticket, and the change happens when that ticket is open in front of you.

Here is the failure this rule prevents. Suppose a retro decides a field is "a confirmed dead end" and pastes that line into the analysis of two sibling tickets. If the conclusion is wrong, both siblings now skip the real cause, because their own notes say it is settled. Nothing in those notes shows where the claim came from. An action item says "re-test this" instead of "this is settled", and it leaves a trail back to the retro that raised it.

The sample tickets show the rule working. [TKT-103](../tickets/TKT-103/analysis.md)'s own note ruled out a unit field by its name alone. The [TKT-102 retro](TKT-102.md) doubted that note, and filed AI-02 against TKT-103 instead of editing it. When TKT-103 picked up AI-02, the re-test found the cause.

See the [glossary](../GLOSSARY.md#retro) for the terms used here.
