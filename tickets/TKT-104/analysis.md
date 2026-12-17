# TKT-104 analysis

Dated entries, newest last. What I tried, what it showed, what I ruled out.

## 2026-09-15

- All 9 doubles have a timeout logged on the first `write_order` attempt and success on the second.

## 2026-09-16

- Warehouse API docs: it accepts an idempotency key header. The flow never sent one.
