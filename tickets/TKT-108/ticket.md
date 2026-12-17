---
id: TKT-108
title: PO lookups retry more than the flow allows
client: marrowgate
opened: 2026-11-24
due: 2026-12-08
status: open
integration: integrations/invoice-approval.json
observed:
  - invoice-approval/fetch_po retries 5
---

## Problem

The PO system's team says our flow hammers them during their nightly maintenance window.

## What I found

Their access log shows 5 retries of one lookup inside a minute. The flow declares 3. Same stacking as TKT-104 is the first guess: the connector may retry on its own under the flow's retry. Not confirmed.

## What I changed

<!-- The change, and where it lives. -->

## How I verified

<!-- The check you ran and what it showed. `q close` refuses while this is empty. -->

## State history

| Date | State | Note |
|------|-------|------|
| 2026-11-24 | open |  |
