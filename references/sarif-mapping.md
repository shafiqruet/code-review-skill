# SARIF mapping

`output.formats` includes `sarif` when CI code scanning consumes results. Mapping is direct; no re-analysis.

| SARIF field | Source |
|---|---|
| `runs[0].tool.driver.name` | `"code-review"` |
| `runs[0].tool.driver.version` | `run.skill_version` |
| `runs[0].tool.driver.rules[]` | One per distinct `check_id`; `id`, `shortDescription.text` = check `name`, `helpUri` = first `references[]`, `defaultConfiguration.level` |
| `runs[0].results[].ruleId` | `check_id` |
| `runs[0].results[].level` | `blocker`/`major` → `error`, `minor` → `warning`, `nit` → `note` |
| `runs[0].results[].message.text` | `title` + newline + `explanation` |
| `runs[0].results[].locations[0].physicalLocation.artifactLocation.uri` | `location.file` |
| `runs[0].results[].locations[0].physicalLocation.region` | `line_start`, `line_end`, column `1` |
| `runs[0].results[].partialFingerprints.primaryLocationLineHash` | `fingerprint` |
| `runs[0].invocations[0].executionSuccessful` | `true` when `errors[]` has no `retryable: false` |

Export limits: GitHub rejects a SARIF file over 10 MB gzipped or over 25,000 results. The exporter keeps the highest-severity results up to 25,000, records `truncated: true` and the omitted count in run properties, and `--check` fails if a sample export exceeds 8 MB.

## Example

```json
{
  "version": "2.1.0",
  "runs": [{
    "tool": {"driver": {"name": "code-review", "version": "0.1.0", "rules": [{"id": "CR-ERR-001"}]}},
    "results": [{
      "ruleId": "CR-ERR-001",
      "level": "error",
      "message": {"text": "Session write failure ignored\nreset clears tabs after a failed write"},
      "locations": [{"physicalLocation": {"artifactLocation": {"uri": "src/session.rs"}, "region": {"startLine": 34, "endLine": 34, "startColumn": 1}}}],
      "partialFingerprints": {"primaryLocationLineHash": "sha256:..."}
    }],
    "invocations": [{"executionSuccessful": true}]
  }]
}
```
