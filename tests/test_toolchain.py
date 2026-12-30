"""Toolchain detection and tool execution edge cases."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from config import default_config
from detect_toolchain import detect_toolchain
from run_tools import _tool_status, run_tools


class ExplicitToolchainTests(unittest.TestCase):
    def test_explicit_commands_are_runnable_when_execution_is_allowed(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            (repo / "pyproject.toml").write_text("[project]\nname = 'x'\n", encoding="utf-8")
            (repo / "a.py").write_text("x = 1\n", encoding="utf-8")
            config = default_config()
            config["tooling"]["detect"] = "explicit"
            config["tooling"]["commands"] = {"lint": "ruff check ."}
            toolchain = detect_toolchain(repo, ["a.py"], config)
            tools = toolchain["roots"][0]["tools"]
            self.assertEqual("lint", tools[0].get("tool"))
            self.assertEqual((False, "unavailable"), _tool_status(tools[0], False))
            self.assertEqual((True, "ok"), _tool_status(tools[0], True))


class TestCountParsingTests(unittest.TestCase):
    def test_test_runner_counts_are_parsed_as_numbers(self):
        with tempfile.TemporaryDirectory() as directory:
            repo = Path(directory)
            config = default_config()
            config["tooling"]["execute_project_code"] = True
            toolchain = {
                "roots": [
                    {
                        "root": ".",
                        "tools": [
                            {
                                "tool": "pytest",
                                "kind": "test",
                                "command": "pytest -q",
                                "available": True,
                                "version": "8.0",
                            }
                        ],
                    }
                ]
            }
            files = [{"path": "a.py", "hunks": [], "classification": "source"}]
            proc = mock.Mock(
                returncode=0,
                stdout="3 passed, 1 failed, 2 skipped in 0.12s\n",
                stderr="",
            )
            with mock.patch.dict("os.environ", {"CODE_REVIEW_SANDBOX": "1"}), mock.patch(
                "run_tools.run", return_value=proc
            ):
                result = run_tools(repo, repo / "run", toolchain, files, config, execute_project_code=True)
            self.assertEqual(3, result["tests"]["passed"])
            self.assertEqual(1, result["tests"]["failed"])
            self.assertEqual(2, result["tests"]["skipped"])


if __name__ == "__main__":
    unittest.main()
