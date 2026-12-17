---
id: TKT-106
title: Approval emails go to an approver who left
client: marrowgate
opened: 2026-10-20
due: 2026-10-27
status: in-progress
integration: integrations/invoice-approval.json
---

## Problem

Invoices with mismatched lines wait for days. The review email goes to an approver who left in September.

## What I found

`notify_approver` reads a fixed approver list kept in the flow's settings, not the client's staff directory.

## What I changed

Draft: read the approver from the directory group for the cost center. Not deployed.

## How I verified

<!-- The check you ran and what it showed. `q close` refuses while this is empty. -->

## State history

| Date | State | Note |
|------|-------|------|
| 2026-10-20 | open |  |
| 2026-10-21 | in-progress |  |
