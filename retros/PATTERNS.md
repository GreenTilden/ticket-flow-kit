# Patterns

## Plain English

A pattern is a kind of problem that has shown up on more than one ticket, named so you can look for it on purpose next time. This page explains each one. The counts come from the ticket index; if this page and the index ever disagree, the index is right.

---

Patterns are human-named in retros. Shapes are different: `q shapes` finds them by machine in the flow artifacts. A pattern says "this kind of thing goes wrong"; a shape says "these steps keep appearing together". See the [glossary](../GLOSSARY.md#pattern).

<!-- q:begin frequency -->
| Pattern | Count | Tickets |
|---------|-------|---------|
| [field-mapping-drift](#field-mapping-drift) | 3 | [TKT-101](../tickets/TKT-101/ticket.md), [TKT-102](../tickets/TKT-102/ticket.md), [TKT-103](../tickets/TKT-103/ticket.md) |
| [invisible-whitespace](#invisible-whitespace) | 1 | [TKT-107](../tickets/TKT-107/ticket.md) |
| [retry-without-idempotency](#retry-without-idempotency) | 1 | [TKT-104](../tickets/TKT-104/ticket.md) |
<!-- q:end frequency -->

## field-mapping-drift

An upstream system renames a field or changes what a value means, and a mapping keeps reading the old name or the old meaning. Nothing errors. The output is quietly wrong. Look for it when a flow that worked for months starts producing bad data on a specific date. Check the upstream change log for that date, and diff a captured sample payload against a fresh one.

## retry-without-idempotency

A step that creates something is set to retry, but the far side cannot tell a retry from a new request. A timeout after a successful write turns into a duplicate. Look for it on every `write` step with a retry policy. The fix is an idempotency key, or a lookup before the write.

## invisible-whitespace

A space or line break sits next to a value where no screen shows it: around a reference chip in a builder, or at the end of a pasted id. Exact-match lookups fail on some records and not others. `q lint` catches the reference case in artifacts.
