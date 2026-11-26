# Semgrep rules

Pattern rules for team-specific syntax where a match is necessary but not
sufficient evidence. A hit sets the tool-corroboration term `T = 0.50`; it is
never a finding by itself.

Run with:

```bash
semgrep --config checks/semgrep/ --json --metrics=off --error --quiet
```

Every rule needs a passing and failing fixture in the same directory, a
severity, and a redistribution-compatible license recorded in
`THIRD_PARTY_NOTICES`.
