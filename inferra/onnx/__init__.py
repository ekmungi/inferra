"""The built-in ONNX runner: a model exported to ONNX runs from its model.json alone, with no Python file.

onnxruntime is imported only when a network loads, so Inferra starts without it and lists such a
model as unavailable, with the command that installs the runner (`uv sync --extra onnx`).
"""

from inferra.onnx.runner import OnnxModel, providers
from inferra.onnx.settings import ADAPTER, OnnxSettings, check_model, read_settings, runtime_installed

__all__ = ["ADAPTER", "OnnxModel", "OnnxSettings", "check_model", "providers", "read_settings", "runtime_installed"]
