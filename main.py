"""
main.py
-------
Application entry point for Findix365.

Default mode (local web ERP/CRM workstation):
    python main.py

Headless / browserless mode:
    python main.py --no-browser

Fallback Tkinter desktop mode:
    python main.py --desktop
    python main.py --tk
"""
import os
import shutil
import subprocess
import sys
import time
import webbrowser

from src.core.config import APP_SETTINGS
from src.core.logger import get_logger
from src.core.paths import get_data_path

logger = get_logger("main")

_BROWSER_DELEGATION_GRACE_SEC = 5.0


def _enable_windows_dpi_awareness() -> None:
  if sys.platform != "win32":
    return
  try:
    import ctypes
    ctypes.windll.shcore.SetProcessDpiAwareness(1)
  except Exception:
    try:
      import ctypes
      ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
      pass


def _find_app_browser() -> str | None:
  """Locate Chrome or Edge to launch the workstation in standalone --app window mode."""
  candidates = [
    r"C:\Program Files\Google\Chrome\Application\chrome.exe",
    r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Google\Chrome\Application\chrome.exe"),
    r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
    r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
  ]
  for path in candidates:
    if path and os.path.isfile(path):
      return path
  for name in ("google-chrome", "chromium", "chrome", "msedge"):
    found = shutil.which(name)
    if found:
      return found
  return None


def _build_app_browser_command(browser_exe: str, url: str, profile_dir: str | None = None) -> list[str]:
  """Build dedicated Chromium/Edge --app command arguments with an isolated profile directory."""
  user_data_dir = profile_dir or get_data_path(os.path.join("cache", "desktop_profile"))
  os.makedirs(user_data_dir, exist_ok=True)
  return [
    browser_exe,
    f"--app={url}",
    f"--user-data-dir={user_data_dir}",
    "--window-size=1440,920",
    "--no-first-run",
    "--no-default-browser-check",
  ]


def _run_tk_mode() -> None:
  _enable_windows_dpi_awareness()
  import tkinter as tk
  from src.ui.app import BusinessCRMApp
  root = tk.Tk()
  BusinessCRMApp(root)
  logger.info("Tkinter GUI ready, starting mainloop.")
  root.mainloop()


def _run_web_workstation(no_open: bool = False) -> None:
  import src.web.server as web_server

  host = APP_SETTINGS["host"]
  requested_port = APP_SETTINGS["port"]
  srv = web_server.Findix24Server()
  port = srv.start(host=host, port=requested_port)
  url = f"http://{host}:{port}/"
  logger.info("Findix365 local ERP/CRM workstation ready: %s", url)
  if sys.stdout is not None and hasattr(sys.stdout, "write"):
    print(f"Findix365 ready: {url}", flush=True)

  proc = None
  launch_ts = 0.0
  if not no_open:
    browser_exe = _find_app_browser()
    if browser_exe:
      try:
        cmd = _build_app_browser_command(browser_exe, url)
        launch_ts = time.monotonic()
        proc = subprocess.Popen(cmd)
      except Exception as exc:
        logger.warning("Failed to launch browser app mode, falling back to default browser: %s", exc)
        webbrowser.open(url)
    else:
      webbrowser.open(url)

  try:
    while True:
      if proc is not None and proc.poll() is not None:
        elapsed = time.monotonic() - launch_ts
        if elapsed < _BROWSER_DELEGATION_GRACE_SEC:
          logger.info(
            "Browser launcher exited after %.2fs (delegated to existing browser process); keeping server running.",
            elapsed,
          )
          proc = None
        else:
          # Stop the local server cleanly when the user closes the desktop app window
          break
      time.sleep(0.6)
  except KeyboardInterrupt:
    pass
  finally:
    srv.stop()


def main(argv: list[str] | None = None) -> None:
  args = sys.argv[1:] if argv is None else list(argv)
  logger.info("Starting application - Findix24")
  try:
    if "--desktop" in args or "--tk" in args:
      _run_tk_mode()
    else:
      _run_web_workstation(no_open="--no-browser" in args)
  except Exception as exc:
    logger.critical("Application crashed unexpectedly: %s", exc, exc_info=True)
    sys.exit(1)


if __name__ == "__main__":
  main()
