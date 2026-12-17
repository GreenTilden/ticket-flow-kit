---
id: TKT-102
title: Complete vendor forms get the missing-fields email
client: marrowgate
opened: 2026-08-18
due: 2026-08-25
status: done
closed: 2026-08-26
integration: integrations/vendor-onboarding.json
---

## Problem

New vendors fill in every field and still get an email asking for missing fields. Two vendors gave up.

## What I found

`check_complete` tests for `tax_registration`. The form tool renamed that field to `registration_number` on 2026-08-12. Every form since then counts as incomplete.

## What I changed

Pointed `check_complete` and `fetch_registry` at `registration_number`. Added a captured sample form to `sources/` so the next rename shows up as a diff.

## How I verified

Submitted the captured sample form to the staging flow: it took the complete branch and created vendor V-0442 in the ERP sandbox. Submitted a form with the field blank: it took the missing-fields branch.

## State history

| Date | State | Note |
|------|-------|------|
| 2026-08-18 | open |  |
| 2026-08-19 | in-progress |  |
| 2026-08-22 | waiting | asked for form tool change log |
| 2026-08-25 | in-progress |  |
| 2026-08-26 | done |  |
