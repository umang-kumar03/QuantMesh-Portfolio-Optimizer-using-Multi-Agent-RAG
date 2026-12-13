"""Shared script setup: project root on sys.path and the explicit --synthetic-demo switch."""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def apply_mode(synthetic_demo: bool) -> None:
    if synthetic_demo:
        os.environ["QUANTMESH_DATA_MODE"] = "synthetic_demo"
        print("*" * 78)
        print("* SYNTHETIC DEMO MODE: data is generated, NOT real market data.            *")
        print("* Outputs go to separate demo paths (QuantMesh_demo.db, models/demo, ...). *")
        print("*" * 78)
    from quantmesh.config import reset_settings_cache
    reset_settings_cache()
