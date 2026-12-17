# TKT-103 analysis

Dated entries, newest last. What I tried, what it showed, what I ruled out.

## 2026-08-21

- Flags jumped from about 15 a night to 1,904 on 08-19.
- Unit field: the count field has the same name and type as in July. Ruled out as the cause. (I compared the field's name, not its values.)
- Reconcile timing: the job still runs after the warehouse export. Not the cause.

## 2026-08-24

- No other lead. Asked the warehouse whether their count export changed on 08-19.

## 2026-08-27

- No answer from the warehouse yet. The backlog has AI-02 open against this ticket: re-test the unit field against a fresh sample.
- Fresh sample: bulk SKUs now report cases. My 08-21 note was wrong. It ruled the field out by its name alone.
