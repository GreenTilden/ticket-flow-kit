---
id: TKT-104
title: Order sync writes some orders twice
client: fernhollow
opened: 2026-09-14
due: 2026-09-21
status: done
closed: 2026-09-18
integration: integrations/order-sync.json
observed:
  - order-sync/write_order retries 3
---

## Problem

The warehouse shipped two copies of some orders. Support found 9 doubles in one week.

## What I found

The warehouse API sometimes times out after it has already accepted an order. `write_order` retries up to 3 times and nothing tells the warehouse the second call is the same order, so it makes a new one.

## What I changed

`write_order` now sends the storefront order id as an idempotency key. A retry of the same order returns the warehouse order it already made.

## How I verified

Replayed 40 orders from the test feed with a forced timeout on the first write. Before the change: 9 duplicates in the warehouse sandbox. After: 40 orders, 0 duplicates.

## State history

| Date | State | Note |
|------|-------|------|
| 2026-09-14 | open |  |
| 2026-09-15 | in-progress |  |
| 2026-09-18 | done |  |
