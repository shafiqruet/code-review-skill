# CLI wrapper

```bash
pipx install -e ./cli
code-review --check
code-review review --base origin/main --head HEAD
code-review audit --root . --budget-files 120
```

The wrapper runs the repository's `scripts/pipeline.py`. For a non-editable
install, set `CODE_REVIEW_HOME=/path/to/code-review-skill`. The CLI and the
in-session skill share the same pipeline, artifacts, and exit codes.
