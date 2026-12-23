## What this changes

<!-- One or two sentences. Link the issue if there is one. -->

## Why

<!-- The problem it solves. For a calculation change, say what the old number was
and what it becomes, and where the new value comes from. -->

## How it was checked

- [ ] `python -m pytest -q --ignore=tests/test_ui_browser.py -m "not slow"`
- [ ] `python scripts/crosscheck_brightway.py --require-brightway`
- [ ] `python scripts/check_quality.py` (ruff + mypy against the baseline)
- [ ] Frontend, if touched: `npm --prefix frontend run build` and `npm --prefix frontend test`

## Checklist

- [ ] No solver or matrix change without a written proposal in `docs/perf_proposal.md`
- [ ] No new number without a source, a test, and an entry in `docs/claims_register.md`
- [ ] `data_status` labels are honest for anything new (`derived`, `assumption`, `literature`)
- [ ] `CHANGELOG.md` updated when user-visible behaviour changes
- [ ] No secrets, keys, or licensed data added

## Notes for review

<!-- Anything a reviewer should look at first, or anything deliberately left out. -->
