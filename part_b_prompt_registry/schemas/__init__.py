"""Pydantic v2 I/O contracts. Registry entries reference these by dotted path."""
import importlib

from pydantic import BaseModel


def resolve(dotted: str) -> type[BaseModel]:
    """Resolve 'schemas.classifier.ClassifierInput' -> class."""
    module, _, name = dotted.rpartition(".")
    return getattr(importlib.import_module(module), name)
