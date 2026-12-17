# ticket-flow-kit memory

## Session Status
- **Status**: active
- **Current Focus**: first version complete; awaiting the author's review before any publication.
- **Blockers**: none
- **Next Steps**: review README output against a fresh run; decide whether to publish.
- **Last Updated**: 2026-12-16

## Project Identity
- **Purpose**: Show, with invented data, how a solo contractor keeps a defensible working copy of a client ticket queue and carries lessons from one ticket to the next.
- **Name**: ticket-flow-kit
- **Repo**: local git repository, no remote
- **Stack**: Python 3 standard library only
- **Ports**: none
- **Deploy Target**: none; `q lab` and `q kb` write static files you open locally

## Architecture & Patterns
- `tfk/cli.py` dispatches commands. One module per feature: `tickets`, `flows`, `render`, `shapes`, `ingest`, `lab`, `retros`, `index`, `lint`, `audit`, `markdown`, `kb`.
- `tfk/result.py` holds the three states and the exit codes (0 pass, 1 fail, 2 usage, 3 could not check).
- Generated regions in Markdown sit between `<!-- q:begin NAME -->` and `<!-- q:end NAME -->`; everything else in those files is hand-written.
- Tests build throwaway queues with `tests/helpers.py`; sample-data tests guard that committed generated files are current.

## Decisions
- **2026-12-16**: One folder per ticket (`tickets/<ID>/`) with a status field, instead of `queue/` and `done/` folders.
- **2026-12-16**: Patterns are human-named in retros; shapes are machine-found by `q shapes`. Kept separate on purpose.
- **2026-12-16**: `site/` is gitignored; one dashboard screenshot is committed for the README.
