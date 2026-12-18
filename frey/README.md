# frey/ — Frey's part of this fork

This fork of [models.dev](https://github.com/anomalyco/models.dev) (MIT) is where Frey's model facts are
reviewed before any client uses them for prices (AD132 ⑤). Upstream's files are never edited here.

| File | What |
|---|---|
| `models_facts.py` | The generator: models.dev's TOML → Frey's facts table (the same file as Frey's `src/frey/tools/models_facts.py`) |
| `vendors.toml` | Frey's presets and the models.dev provider each maps to (the same file as Frey's `src/frey/configs/vendors.toml`) |
| `facts-1.schema.json` | The table's schema (the same file as Frey's `src/frey/schemas/models/facts-1.schema.json`) |
| `overrides/models-facts-overrides.toml` | Our corrections over models.dev's data |
| `overrides/vendor-features.toml` | T-0187: what vendors offer besides the model (search endpoints, tools they run), each fact with where it was read (the same file as Frey's `src/frey/configs/vendor-features.toml`) |
| `facts_report.py`, `test_facts_report.py` | What a sync changes: prices moved by more than 30 %, models removed, new models; the schema; what needs a person (`--verdict`) |
| `sync.sh` | Makes the week's sync commit and its report (or by hand: `git remote add upstream …; git switch -c frey-sync/x; bash frey/sync.sh /tmp/sync`) |
| `weekly.sh` | T-0251: the weekly run of `.github/workflows/frey-sync.yml` — `sync.sh`, then models.dev's own `bun validate`, the catalog's `check_models_facts.py` and the report's verdict; nothing to look at → the commit goes straight onto `dev` and open sync pull requests are closed; otherwise a pull request with the reasons on top |
| `merge_upstream.sh` | T-0189 ③ (B-0025): how `sync.sh` takes upstream — merged here, `.github/workflows/` kept as the fork's, the result one commit onto the sync branch (the workflow's token cannot push commits that touch workflow files); the workflow files not taken go at the end of the report; a conflict elsewhere stops (exit 3) |
| `upstream-dev` | The upstream commit the last sync took (written by `merge_upstream.sh`): the next sync merges from there |

`dev` is the checked branch: each week's sync goes onto it by itself when the checks pass and nothing in the
report needs a person — a first-party price jumping 3x, a provider gone wholesale, a table that does not fit
(`facts_report.py`, thresholds calibrated on 11-23 → 12-18) — and opens a pull request otherwise (T-0251).
`lannerk/agent-catalog` builds `catalog/models-facts.json` from `dev` every week. The skeleton of this
directory is in Frey's own repository (`ops/release/models.dev/`): change it there, then push here.
