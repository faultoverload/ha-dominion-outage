"""Load the pure-Python modules without importing homeassistant."""

from pathlib import Path
import sys
import types

PKG = Path(__file__).resolve().parents[1] / "custom_components" / "dominion_outage"
pkg = types.ModuleType("dominion_outage")
pkg.__path__ = [str(PKG)]
sys.modules.setdefault("dominion_outage", pkg)
