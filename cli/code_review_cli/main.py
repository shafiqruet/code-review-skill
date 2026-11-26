"""pipx-installable wrapper for the code-review skill.

The deterministic implementation lives in the repository's ``scripts/``
directory; the wrapper locates that directory rather than duplicating it. Set
``CODE_REVIEW_HOME`` for a non-editable install or any layout outside the
source tree.
"""

from __future__ import annotations

import importlib.util
import os
import sys
from pathlib import Path


def _candidates() -> list[Path]:
    roots: list[Path] = []
    env = os.environ.get("CODE_REVIEW_HOME")
    if env:
        roots.append(Path(env))
    roots.extend(
        [
            Path(__file__).resolve().parents[2],
            Path.cwd(),
            Path.cwd().parent,
        ]
    )
    return roots


def find_pipeline() -> Path:
    for root in _candidates():
        candidate = root / "scripts" / "pipeline.py"
        if candidate.exists():
            return candidate.resolve()
    raise SystemExit(
        "code-review: cannot find scripts/pipeline.py. Set CODE_REVIEW_HOME to the "
        "code-review-skill checkout, or install with pipx install -e ./cli."
    )


def main(argv: list[str] | None = None) -> int:
    pipeline_path = find_pipeline()
    spec = importlib.util.spec_from_file_location("code_review_pipeline", pipeline_path)
    if spec is None or spec.loader is None:
        raise SystemExit(f"code-review: cannot load {pipeline_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return int(module.main(sys.argv[1:] if argv is None else argv))


if __name__ == "__main__":
    sys.exit(main())
