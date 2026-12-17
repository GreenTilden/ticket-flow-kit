# ticket-flow-kit

A working copy of a client's ticket queue, kept as plain files, with a small command-line tool that makes each ticket's work explainable and defensible. It draws the integration flows a ticket touches, refuses to close a ticket without a written check, and carries what one ticket taught you to the next one through a short retro.

All tickets, flows, clients, and companies in this repo are invented for the example. Stdlib Python 3 only: nothing to install.

## Plain English

You work a client's tickets. Their tracker is the official record. This repo is your own copy, where each ticket gets a folder holding what was asked, what you tried, what you changed, and how you proved it worked.

The tool reads those folders. It draws the flow a ticket is about, so you can see where a retry or a skipped step lives. It won't let you close a ticket until you've written down how you checked the fix. When a ticket closes, you write a short retro, and the next ticket starts from what that one taught you.

---

## The loop

![The working loop: ticket, retro, patterns and backlog, index, knowledge base, audit](docs/img/loop.svg)

In words: you work a ticket in its folder. When it closes, you write a retro. The retro names any pattern the ticket showed and files follow-up work in a backlog. `q index` rebuilds the ticket index from the retros. `q kb` turns every document into a small local site whose front page shows where you left off. `q audit` checks that the pieces still agree. The next ticket starts with the patterns and the open backlog in view.

The claim this repo supports: knowledge from one ticket reaches the next ticket through a retro, not through memory. [TKT-103](tickets/TKT-103/analysis.md) is the worked example. While it was open, the retro on another ticket filed an action item against it. The item said to re-test something TKT-103's own notes had ruled out, and the re-test found the cause.

## Quick start (2 minutes)

From the repo folder, with Python 3 (tested on 3.11.2):

```
python3 -m unittest discover -s tests
```

```
Ran 104 tests
OK
```

See the queue:

```
$ bin/q list
ID       STATUS       OPENED      FLOW                 TITLE
TKT-101  done         2026-08-04  return-label         Return labels print the billing address
TKT-102  done         2026-08-18  vendor-onboarding    Complete vendor forms get the missing-fields email
TKT-103  done         2026-08-20  inventory-reconcile  Nightly reconcile flags every SKU
TKT-104  done         2026-09-14  order-sync           Order sync writes some orders twice
TKT-105  waiting      2026-10-02  catalog-publish      Catalog publish stops on one bad product
TKT-106  in-progress  2026-10-20  invoice-approval     Approval emails go to an approver who left
TKT-107  done         2026-11-03  invoice-approval     Purchase-order lookups find nothing for some invoices
TKT-108  open         2026-11-24  invoice-approval     PO lookups retry more than the flow allows

3 open, 5 done
(exit 0)
```

Try to close a ticket whose "How I verified" section is empty:

```
$ bin/q close TKT-106
refused: TKT-106: 'How I verified' is empty. Write the check you ran and what it showed, then close.
(exit 1)
```

Draw the flow a ticket is about. It prints a text view and writes an SVG:

```
$ bin/q flow TKT-104
Order sync: storefront to warehouse  (integrations/order-sync.json, 5 steps)

 1  trigger    new_order         New storefront order                on error: halt
                -> fetch_order
 2  fetch      fetch_order       Get full order                      on error: retry 3
                -> map_to_warehouse
 3  transform  map_to_warehouse  Map to warehouse format             on error: halt
                -> write_order
 4  write      write_order       Create warehouse order              on error: retry 3
                -> notify_sales
 5  notify     notify_sales      Post to sales channel               on error: skip

Wrote out/TKT-104-order-sync.svg
(exit 0)
```

![Order sync flow drawn by q flow: five steps from trigger to notify, each with its error policy](docs/img/order-sync-flow.svg)

In words: a new storefront order triggers the flow. It fetches the full order (retry 3 times on error), maps it to the warehouse format (halt on error), creates the warehouse order (retry 3 times), and posts to a sales channel (skip on error). TKT-104 was about the fourth step: a retry after a timeout created a duplicate order.

Find step runs that recur across artifacts:

```
$ bin/q shapes
Scanned 6 artifacts for runs of 3+ steps (action[error policy]).

Shape 1: trigger[halt] -> fetch[retry] -> transform[halt]
  found in 4 artifacts:
    catalog-publish   schedule -> fetch_catalog -> to_storefront
    invoice-approval  invoice_received -> fetch_po -> match_lines
    order-sync        new_order -> fetch_order -> map_to_warehouse
    return-label      return_requested -> fetch_order -> build_label

Shape 2: fetch[retry] -> transform[halt] -> write[retry] -> notify[skip]
  found in 3 artifacts:
    order-sync         fetch_order -> map_to_warehouse -> write_order -> notify_sales
    return-label       fetch_order -> build_label -> write_label -> email_customer
    vendor-onboarding  fetch_registry -> normalize -> write_vendor -> notify_buyer

Shape 3: trigger[halt] -> fetch[retry] -> transform[halt] -> write[retry] -> notify[skip]
  contains shapes 1 and 2, listed on their own because more artifacts show them.
  found in 2 artifacts:
    order-sync    new_order -> fetch_order -> map_to_warehouse -> write_order -> notify_sales
    return-label  return_requested -> fetch_order -> build_label -> write_label -> email_customer

Shape 4: fetch[retry] -> transform[halt] -> branch[halt]
  found in 2 artifacts:
    inventory-reconcile  fetch_book -> diff_counts -> over_tolerance
    invoice-approval     fetch_po -> match_lines -> route

39 other runs appear in only one artifact. One instance is not a shape.
Verdict only: no template was written.
(exit 0)
```

Read every ticket and artifact into facts, and see where they disagree:

```
$ bin/q ingest
Read 14 files into 248 facts: 213 declared, 2 observed, 33 derived

fail: 1 conflict(s) between what a file declares and what a ticket observed:
  step:invoice-approval/fetch_po step.retries: integrations/invoice-approval.json declares 3, tickets/TKT-108/ticket.md observed 5
(exit 1)
```

Catch the bug class behind TKT-107:

```
$ bin/q lint tickets/TKT-107/sources/invoice-approval.before.json
fail: tickets/TKT-107/sources/invoice-approval.before.json (2 references checked)
  step fetch_po, params.po_number: trailing whitespace around a reference: "{{invoice_received.po_number}} ". Use "{{invoice_received.po_number}}".
(exit 1)
```

See one client's cycle times and due dates:

```
$ bin/q client fernhollow
Client: fernhollow

| Ticket | Title | Status | Opened | Due | Closed | Cycle time | Due date |
|--------|-------|--------|--------|-----|--------|------------|----------|
| [TKT-101](../tickets/TKT-101/ticket.md) | Return labels print the billing address | done | 2026-08-04 | 2026-08-11 | 2026-08-07 | 3 days | on time |
| [TKT-103](../tickets/TKT-103/ticket.md) | Nightly reconcile flags every SKU | done | 2026-08-20 | 2026-08-27 | 2026-08-28 | 8 days | late by 1 day |
| [TKT-104](../tickets/TKT-104/ticket.md) | Order sync writes some orders twice | done | 2026-09-14 | 2026-09-21 | 2026-09-18 | 4 days | on time |
| [TKT-105](../tickets/TKT-105/ticket.md) | Catalog publish stops on one bad product | waiting | 2026-10-02 | 2026-10-16 | - | open | due 2026-10-16 |

3 closed, 1 open. Median cycle time 4 days. 2 of 3 closed tickets met their due date.
(exit 0)
```

Check that the pieces agree:

```
$ bin/q audit
1. pass            every ticket folder has an index row
   8 ticket folders, 8 index rows.
2. pass            pattern tags and PATTERNS.md sections match
   3 tags, each with a section, and no extra sections.
3. pass            every drawing has an 'In words:' block
   3 drawings, each followed by 'In words:'.
4. pass            none of nine common credential shapes in tracked files
   82 text files scanned (git ls-files) for 9 shapes; none found. A pass is not proof that no secret is present.
5. pass            every index lesson and tag comes from a retro
   5 lessons, each backed by a retro file.
6. pass            every action item is well formed and cites retros that exist
   6 items, 2 checked; ids unique, every citation is a retro that exists.
7. pass            nothing cites a ticket or action item dated after it
   20 dated citations across 5 retros, 6 action items and 15 analysis entries; none cites anything dated after it.

overall: pass. This is a report; it blocks nothing.
(exit 0)
```

Build the local site and open `site/index.html`. A second run writes only pages that changed, so its counts differ:

```
$ bin/q kb
site/: 33 pages written, 0 unchanged.
Open site/index.html in a browser.
(exit 0)
```

![The site's front page: the ticket touched last, the ticket table with lessons and pattern tags, the pattern list, the open backlog, and the clients](docs/img/kb-dashboard.png)

In words: the front page leads with the ticket you touched last, from git history, with a badge saying how fresh that is. Below it are every ticket with its lesson and pattern tags, each pattern with the tickets that showed it, the open action items, and one line per client. The screenshot is the one committed sample of the site; `site/` itself is built locally and git ignores it.

## Five ideas

**1. The queue is files.** Each ticket is a folder in `tickets/`: `ticket.md` (frontmatter, then Problem, What I found, What I changed, How I verified, and a dated State history table), `analysis.md` (the reasoning trail, dated entries), and `sources/` (artifacts and scripts for that ticket). Git gives you history and diff for free. Plain text means any editor works and nothing locks you in.

**2. Verify before close.** `q close` refuses while "How I verified" is empty, and template hints in HTML comments don't count as content. The check you write there is what you show the client when they ask how you know it's fixed.

**3. Two instances before a template.** `q shapes` reports a run of steps only when it appears in two or more different artifacts. A run that repeats inside one artifact is still one instance. It prints evidence and writes nothing: a template cut from a single example copies that example's accidents along with its pattern. Shapes are machine-found in artifacts. Patterns are different: people name them in retros. The two meet when a named pattern keeps landing on the same shape.

**4. Declared, observed, derived.** `q ingest` reads every source into flat facts: subject, predicate, object, mode, source file. An artifact declares that a step retries 3 times. A ticket observed 5 retries in an access log. The tool records both and reports the conflict, rather than trusting either. Predicates come from a closed table with a declared cardinality, and `--check` fails when the committed `docs/ingested.json` is out of date.

**5. A retro carries the lesson forward.** `q retro <ID>` starts one from [retros/TEMPLATE.md](retros/TEMPLATE.md). Its one-line lesson and pattern names feed [tickets/INDEX.md](tickets/INDEX.md), and tooling enforces two rules there. A lesson appears only when a retro file exists; otherwise the cell says "no retro yet". A pattern tag appears only when that ticket's retro names it. [retros/PATTERNS.md](retros/PATTERNS.md) mirrors the index, which wins any disagreement. Follow-up work goes to [retros/ACTION-ITEMS.md](retros/ACTION-ITEMS.md), which is append-only by rule. `q audit` checks what a tool can: unique item ids, a "closed by" retro on every checked item, and no citation of a ticket or item dated after it. A retro never edits a sibling ticket's analysis; it files an action item instead. [retros/README.md](retros/README.md) tells the story behind that rule.

Every check answers pass, fail, or could-not-check. A check with nothing to look at says could-not-check. It never passes on an empty input. Terms are defined once in [GLOSSARY.md](GLOSSARY.md).

## Commands

| Command | What it does |
|---------|--------------|
| `q list [--open\|--done]` | List tickets. |
| `q show <ID>` | Print one ticket. |
| `q new <ID> "<title>" [--client SLUG]` | Start a ticket folder. |
| `q close <ID> [--date YYYY-MM-DD]` | Close a ticket; refuses until "How I verified" is written. |
| `q retro <ID>` | Start a retro for a done ticket. |
| `q index [--check]` | Refresh the index, the pattern counts, and the client tables. |
| `q client <slug>` | Print a client's tickets with cycle time and due dates. |
| `q flow <ID> [--out PATH]` | Draw the ticket's flow as text and SVG. |
| `q lab [--dry-run]` | Publish a static viewer of every ticket with a flow to `lab/`. Deep links: `lab/index.html#TKT-104`. |
| `q shapes` | Report step runs found in 2+ artifacts. |
| `q ingest [--write\|--check]` | Read everything into facts; report conflicts or drift. |
| `q lint [artifact ...]` | Find `{{step.field}}` references with stray whitespace around them. |
| `q audit` | Run seven consistency and data-boundary checks. A report, not a gate. |
| `q kb` | Build the local site into `site/`. Copies raster images and the drawings in `docs/img/`; skips any other SVG. |
| `q loop [--out PATH]` | Draw the loop diagram. |

Exit codes: `0` done, and any check passed. `1` a check failed, or `q` refused. `2` bad arguments or a bad input file; the message names which. `3` could not check.

Generated pages (`lab/`, `site/`) escape every string that comes from a ticket or artifact. They carry a Content-Security-Policy that forbids scripts and requests to other hosts. A link becomes clickable only for http, https, or a relative path. `q kb` copies other files only from an allowlist: raster images (.png, .jpg, .gif) from anywhere, and SVG only from `docs/img/`. An SVG can carry script, so a file such as a client's SVG in a ticket's `sources/` is skipped and named in the output. A symbolic link is never followed, so nothing outside the repo reaches `site/`.

## The flow format

Artifacts in `integrations/` are JSON in an invented format, `tfk-flow/1`. Each step has an `id`, an `action` (`trigger`, `fetch`, `transform`, `branch`, `write`, `notify`), optional `inputs`, `outputs`, and text `params`, `next` links (a step id, or `{"to": id, "when": "condition"}` on a branch), and an error policy: `{"policy": "retry", "retries": 3}`, `{"policy": "skip"}`, or `{"policy": "halt"}`. A text field can pull a value from an earlier step with a reference written `{{step_id.field}}`.

## Known limits

These are open today. None of the sample tickets hits them.

- **Tested on Python 3.11 only.** The code uses nothing newer than 3.8 syntax, but no older version has run the tests.
- **The timeline check has gaps.** It judges a ticket's body text by that ticket's last dated row, so a Problem section that cites a later ticket still passes. It also doesn't flag a ticket id that matches nothing, state rows out of order, a close date before the open date, or an action item filed against a closed ticket.
- **The secret check covers nine credential shapes.** It misses short passwords and webhook URLs. A pass means none of those nine were found.
- **Image copying goes by file extension.** The site builder skips SVG files in a ticket's `sources/` folder, but an SVG saved with a `.png` name is copied.
- **Cycle time needs a date.** A done ticket with no "done" row and no `closed:` date shows as open.
- **TKT-108's state history is incomplete.** It has analysis entries, and its state never leaves "open".

## Why I built it

When you work a client's queue alone, the client's tracker records what was asked and when it closed, not why the fix is right. I keep my own copy so that weeks later I can answer "how do you know?" with the check I ran, and so the next ticket starts from what the last one taught me. The client's tracker stays the official record; this copy holds enough context to defend the work. This repo is a clean-room rebuild of that habit with invented data.

## License

MIT. See [LICENSE](LICENSE).
