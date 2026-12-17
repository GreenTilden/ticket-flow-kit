# TKT-101 analysis

Dated entries, newest last. What I tried, what it showed, what I ruled out.

## 2026-08-04

- Pulled 200 recent labels. 31 wrong, all with different ship and bill addresses.

## 2026-08-05

- Diffed a July order payload against a June one. `shipping` block is now `delivery`. Mapping falls back to billing when `shipping` is empty.
