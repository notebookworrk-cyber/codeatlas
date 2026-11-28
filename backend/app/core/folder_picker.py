"""Native folder dialog via a short-lived subprocess.

The dialog runs in a separate process so it never blocks the event loop or
shares Tk state with the server. Falls back to None if unavailable.
"""

from __future__ import annotations

import subprocess
import sys

_PICKER_SCRIPT = (
    "import sys\n"
    "try:\n"
    "    import tkinter as tk\n"
    "    from tkinter import filedialog\n"
    "    root = tk.Tk()\n"
    "    root.withdraw()\n"
    "    try:\n"
    "        root.attributes('-topmost', True)\n"
    "    except Exception:\n"
    "        pass\n"
    "    initial = sys.argv[1] if len(sys.argv) > 1 and sys.argv[1] else '.'\n"
    "    path = filedialog.askdirectory(initialdir=initial, title='Select a repository folder')\n"
    "    root.destroy()\n"
    "    sys.stdout.write(path or '')\n"
    "except Exception as e:\n"
    "    sys.stdout.write('')\n"
    "    sys.stderr.write(str(e))\n"
    "    sys.exit(1)\n"
)


def pick_directory(initial_dir: str | None = None, timeout: float = 180.0) -> str | None:
    """Open a native folder picker. Returns selected absolute path or None."""
    cmd = [sys.executable, "-c", _PICKER_SCRIPT, initial_dir or ""]
    try:
        proc = subprocess.run(  # noqa: S603 - no shell, fixed script
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
            check=False,
        )
    except (subprocess.TimeoutExpired, OSError):
        return None
    out = (proc.stdout or "").strip()
    return out or None
