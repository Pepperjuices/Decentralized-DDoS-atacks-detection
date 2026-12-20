"""Lazy import of the existing blockchain component (directory has a hyphen)."""
from functools import lru_cache
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
from threading import Lock

_LOAD_LOCK = Lock()


@lru_cache(maxsize=1)
def _load():
    path = Path(__file__).resolve().parent.parent / "blockchain-mvp" / "blockchain.py"
    spec = spec_from_file_location("_ddos_besu", path)
    if spec is None or spec.loader is None:
        raise ImportError("Cannot load blockchain component")
    module = module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def client():
    # Keep one module (and one transaction lock) even during concurrent startup.
    with _LOAD_LOCK:
        return _load()
