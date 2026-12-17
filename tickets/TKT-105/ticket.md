---
id: TKT-105
title: Catalog publish stops on one bad product
client: fernhollow
opened: 2026-10-02
due: 2026-10-16
status: waiting
integration: integrations/catalog-publish.json
---

## Problem

One product with a broken description stopped the hourly publish for half a day. No other listings went out.

## What I found

`write_storefront` halts on any error. The storefront rejected a description over 4,000 characters, and the whole batch stopped.

## What I changed

<!-- The change, and where it lives. -->

## How I verified

<!-- The check you ran and what it showed. `q close` refuses while this is empty. -->

## State history

| Date | State | Note |
|------|-------|------|
| 2026-10-02 | open |  |
| 2026-10-03 | in-progress |  |
| 2026-10-06 | waiting | asked client whether one bad product may be skipped |
