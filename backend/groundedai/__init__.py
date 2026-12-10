"""GroundedAI: grounded question answering over your own documents."""

import os

__version__ = "0.1.0"

# Nothing about the use of the application leaves the machine. These libraries send usage events
# to their makers unless they are told not to, and they read the setting when they are loaded, so
# it is made here, before any module of the application can import them:
# * ONNX Runtime (search by meaning, answer scoring, OCR) connects to Microsoft when a model is
#   loaded ("Telemetry is turned ON by default in the official builds", its Privacy.md);
# * huggingface_hub (only used to download models) reports its requests;
# * LangChain sends whole prompts to LangSmith when tracing was switched on for another program
#   through the environment.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"
for _name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING_V2"):
    os.environ[_name] = "false"
