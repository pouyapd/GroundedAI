# Runs inside the DocStress demo's Web Worker (Pyodide): the unchanged DocStress package and the
# GroundedAI target, with thread pools replaced by inline execution.
import warnings

import js  # noqa: F401 - keeps Pyodide's JS bridge loaded
from pyodide.ffi import to_js

warnings.filterwarnings("ignore", message="Core Pydantic V1 functionality")

from groundedai.webassembly import patch_for_webassembly  # noqa: E402

patch_for_webassembly()

from docstress.browser import info_json, replay_json, run_json, shrink_json  # noqa: E402


def handle_run(request_json, progress):
    return run_json(request_json, lambda done, total, last: progress(done, total, last))


to_js(
    {"info": info_json, "run": handle_run, "replay": replay_json, "shrink": shrink_json},
    dict_converter=js.Object.fromEntries,
)
