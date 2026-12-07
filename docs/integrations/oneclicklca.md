# One Click LCA Export

Source: `OneClickLCA_Export.csv` (semicolon-delimited, headerless).

## What the file is

A **link catalogue**, not a quantitative inventory:

| Column | Meaning |
|---|---|
| 0 | exchange UUID |
| 1 | technosphere reference `<process_uuid>_<flow_uuid>` or elementary label |
| 2 | amount (always `1.0` in this export) |
| 3 | name; technosphere rows start with `Process:` |
| 4 | category path (elementary flows only) |
| 5 | geography (technosphere rows only) |

Observed contents of the supplied file:

- 20,027 rows
- 19,505 technosphere links
- 522 elementary flows
- 17,850 unique processes
- 3,814 unique flow names

Because every amount is `1.0`, it cannot be used directly as foreground
activity data. It is useful for matching process/flow names and UUIDs to
EcoLens databases, or as a checklist of the upstream supply chain behind a
building/product model.

## Convert it

```bash
python scripts/import_oneclicklca.py /path/to/OneClickLCA_Export.csv -o data/external/oneclicklca
```

This writes three files:

- `processes.csv` — `process_uuid, process_name, geography, link_count`
- `flows.csv` — `flow_uuid, flow_name, category`
- `links.csv` — the full parsed link table

Keep the output under `data/external/` or another gitignored location; the
source export and derived catalogues are large and licence-bound to One Click
LCA.

## Matching against EcoLens databases

1. Export the relevant LCA database (USLCI, ecoinvent, Agribalyse) to
   openLCA JSON-LD and index it with `make db-status`.
2. Compare `processes.csv` names/UUIDs with `/api/databases/processes`.
3. Use `/api/databases/to-diagram` or **Link** on a canvas node to pull the
   matched process chain into a project.
4. Replace the placeholder `1.0` amounts with measured foreground quantities
   before calculating.

The parser lives in `src/ecolens/data_io/oneclicklca.py` and is covered by
`tests/test_oneclicklca.py`.
