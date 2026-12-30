"""
src/core/paths.py
-----------------
Path helpers that safely separate read-only bundled assets from writable
runtime files (.env, profiles.json, api_config.json, logs/, cache/, SQLite DB)
in both source runs and frozen PyInstaller builds.
"""
import os
import sys


def _project_root() -> str:
  return os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))


def get_resource_path(relative_path: str) -> str:
  """Return the path to a read-only bundled asset (for example, fonts or static files)."""
  if hasattr(sys, "_MEIPASS"):
    base_path = sys._MEIPASS
  else:
    base_path = _project_root()
  return os.path.join(base_path, relative_path)


def get_data_path(relative_path: str) -> str:
  """Return a persistent writable path outside temporary PyInstaller extraction directories."""
  if getattr(sys, "frozen", False):
    base_path = os.path.dirname(os.path.abspath(sys.executable))
  else:
    base_path = _project_root()
  return os.path.join(base_path, relative_path)
