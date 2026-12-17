---
id: TKT-103
title: Nightly reconcile flags every SKU
client: fernhollow
opened: 2026-08-20
due: 2026-08-27
status: done
closed: 2026-08-28
integration: integrations/inventory-reconcile.json
---

## Problem

The morning summary lists 1,900 SKUs as off by more than 2%. Ops stopped reading it.

## What I found

The warehouse started reporting counts in cases for bulk SKUs on 2026-08-19. The count field kept its name, so nothing in the feed looked different. Book inventory is in single units. `diff_counts` compares the two numbers as if they share a unit.

## What I changed

`diff_counts` now converts cases to units with the pack size from the product record before it compares. SKUs with no pack size halt the run and get named in the error.

## How I verified

Ran the reconcile against the 2026-08-27 snapshot: 14 SKUs flagged, down from 1,904. Ops counted 5 of the 14 by hand and all 5 were real differences.

## State history

| Date | State | Note |
|------|-------|------|
| 2026-08-20 | open |  |
| 2026-08-21 | in-progress |  |
| 2026-08-24 | waiting | asked the warehouse whether their count export changed |
| 2026-08-27 | in-progress | picked up AI-02 from the backlog |
| 2026-08-28 | done |  |
