---
id: TKT-101
title: Return labels print the billing address
client: fernhollow
opened: 2026-08-04
due: 2026-08-11
status: done
closed: 2026-08-07
integration: integrations/return-label.json
link: https://tracker.example.com/FS-2231
---

## Problem

Customers who ship to a different address get a return label addressed to where the card is billed. Carrier pickups fail and the customer calls support.

## What I found

`build_label` maps `ship_from` from `order.billing_address`. The storefront renamed its shipping block from `shipping` to `delivery` in July, and the mapping fell back to billing when `shipping` came back empty. 31 of the last 200 return labels had the wrong address.

## What I changed

Mapped `ship_from` to `order.delivery_address`, with no fallback. A missing delivery address now halts the step instead of guessing.

## How I verified

Replayed the 31 affected orders through the flow in the carrier sandbox. All 31 labels carry the delivery address. Replayed 20 orders with matching addresses: no change in output.

## State history

| Date | State | Note |
|------|-------|------|
| 2026-08-04 | open | reported by support lead |
| 2026-08-05 | in-progress |  |
| 2026-08-07 | done |  |
