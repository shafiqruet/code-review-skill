# Team check packs

Drop a YAML file here (or in any `checks.custom_paths` directory) that uses IDs
`CR-<AREA>-9XX`. A local check obeys the same schema and fixture rule as a
built-in check: `--check` refuses to load it without `failing.diff`,
`passing.diff`, and `expected.json`.

The loader rejects an ID below 900 outside the built-in pack, duplicate IDs,
and any record that fails `schemas/check-1.0.json`.
