# Ticket index

## Plain English

One row per ticket. "What it taught us" links to the ticket's retro; a ticket with no retro says so. The last column lists the patterns that ticket's retro names. That column is the one place that records which ticket shows which pattern.

---

`q index` writes the table below from the tickets and retros. Edit those files, not the table. See the [glossary](../GLOSSARY.md#ticket).

<!-- q:begin index -->
| Ticket | Title | Client | Status | Opened | Closed | What it taught us | Pattern(s) |
|--------|-------|--------|--------|--------|--------|-------------------|------------|
| [TKT-101](TKT-101/ticket.md) | Return labels print the billing address | fernhollow | done | 2026-08-04 | 2026-08-07 | [Labels went to the billing address because the storefront renamed its shipping block; diff a sample payload when output changes on a date.](../retros/TKT-101.md) | [field-mapping-drift](../retros/PATTERNS.md#field-mapping-drift) |
| [TKT-102](TKT-102/ticket.md) | Complete vendor forms get the missing-fields email | marrowgate | done | 2026-08-18 | 2026-08-26 | [A renamed form field made every vendor form look incomplete; the second rename in a month, so it is a pattern.](../retros/TKT-102.md) | [field-mapping-drift](../retros/PATTERNS.md#field-mapping-drift) |
| [TKT-103](TKT-103/ticket.md) | Nightly reconcile flags every SKU | fernhollow | done | 2026-08-20 | 2026-08-28 | [The warehouse switched bulk SKUs to cases; my note ruled the unit field out by its name alone, and an action item from another retro made me re-test it.](../retros/TKT-103.md) | [field-mapping-drift](../retros/PATTERNS.md#field-mapping-drift) |
| [TKT-104](TKT-104/ticket.md) | Order sync writes some orders twice | fernhollow | done | 2026-09-14 | 2026-09-18 | [A write that retries needs an idempotency key, or a timeout after success becomes a duplicate.](../retros/TKT-104.md) | [retry-without-idempotency](../retros/PATTERNS.md#retry-without-idempotency) |
| [TKT-105](TKT-105/ticket.md) | Catalog publish stops on one bad product | fernhollow | waiting | 2026-10-02 | - | no retro yet |  |
| [TKT-106](TKT-106/ticket.md) | Approval emails go to an approver who left | marrowgate | in-progress | 2026-10-20 | - | no retro yet |  |
| [TKT-107](TKT-107/ticket.md) | Purchase-order lookups find nothing for some invoices | marrowgate | done | 2026-11-03 | 2026-11-06 | [A trailing space after a reference chip broke exact-match PO lookups; q lint now catches stray whitespace around references.](../retros/TKT-107.md) | [invisible-whitespace](../retros/PATTERNS.md#invisible-whitespace) |
| [TKT-108](TKT-108/ticket.md) | PO lookups retry more than the flow allows | marrowgate | open | 2026-11-24 | - | no retro yet |  |
<!-- q:end index -->
