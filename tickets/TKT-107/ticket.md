---
id: TKT-107
title: Purchase-order lookups find nothing for some invoices
client: marrowgate
opened: 2026-11-03
due: 2026-11-10
status: done
closed: 2026-11-06
integration: integrations/invoice-approval.json
---

## Problem

About one invoice in ten goes to manual review with "no matching PO", even though the PO exists.

## What I found

`fetch_po` sends `po_number` as `"{{invoice_received.po_number}} "`, with a trailing space. The flow builder shows the field as a chip, so the space is invisible there. The PO system trims input on most search paths but not on the exact-match path used for POs with a letter suffix. Those are the ones that fail.

## What I changed

Removed the trailing space. Added `q lint` to catch a reference with stray whitespace in any text field. The before copy of the artifact is in `sources/`.

## How I verified

`q lint tickets/TKT-107/sources/invoice-approval.before.json` fails on the field; the fixed artifact passes. Replayed 25 invoices with suffixed POs in staging: 25 matched, 0 went to manual review.

## State history

| Date | State | Note |
|------|-------|------|
| 2026-11-03 | open |  |
| 2026-11-04 | in-progress |  |
| 2026-11-06 | done |  |
