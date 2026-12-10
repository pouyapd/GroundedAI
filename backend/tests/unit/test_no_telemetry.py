"""Nothing about the use of the application is sent to anyone.

Found on 2026-12-10: the official ONNX Runtime build connects to Microsoft when a model is
loaded. The check runs in a new process, because the setting must be there before the import.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from pathlib import Path

PACKAGE = Path(__file__).resolve().parents[2] / "groundedai"


def test_usage_reporting_is_off_before_anything_else_is_loaded() -> None:
    code = (
        "import sys, os, groundedai;"
        "assert 'onnxruntime' not in sys.modules;"
        "print(os.environ['ORT_DISABLE_TELEMETRY'], os.environ['HF_HUB_DISABLE_TELEMETRY'],"
        " os.environ['LANGSMITH_TRACING'], os.environ['LANGCHAIN_TRACING_V2'])"
    )
    environment = {
        **os.environ,
        "PYTHONPATH": str(PACKAGE.parent),
        "ORT_DISABLE_TELEMETRY": "0",  # set by something else on the machine
        "LANGSMITH_TRACING": "true",
        "LANGCHAIN_TRACING_V2": "true",
    }
    done = subprocess.run(  # noqa: S603 - our own command
        [sys.executable, "-c", code], env=environment, capture_output=True, text=True, check=True
    )
    assert done.stdout.split() == ["1", "1", "false", "false"]


def test_langsmith_does_not_trace() -> None:
    from langsmith.utils import tracing_is_enabled

    import groundedai  # noqa: F401 - sets the environment

    assert not tracing_is_enabled()


def test_the_runtime_is_imported_only_inside_functions() -> None:
    # An import at module level could run before the package sets the environment in a tool that
    # imports a module file directly.
    for path in PACKAGE.rglob("*.py"):
        assert not re.search(
            r"(?m)^(?:import|from) (?:onnxruntime|rapidocr)\b", path.read_text(encoding="utf-8")
        ), path
