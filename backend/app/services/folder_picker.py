"""Native OS folder chooser for the local web app.

The backend runs on the user's own computer, so it can open the operating
system's folder dialog in a child process and return the chosen path. This
avoids asking the browser for an arbitrary filesystem path.
"""

import subprocess
import sys

_PICKER_SCRIPT = (
    "import tkinter as tk\n"
    "from tkinter import filedialog\n"
    "root = tk.Tk()\n"
    "root.withdraw()\n"
    "root.attributes('-topmost', True)\n"
    "path = filedialog.askdirectory(title='Select a workspace folder')\n"
    "print(path or '')\n"
)


def pick_folder(timeout: int = 600) -> dict:
    """Open the native folder dialog. Returns {picked: bool, path, available, message}."""
    try:
        proc = subprocess.run(
            [sys.executable, "-c", _PICKER_SCRIPT],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except FileNotFoundError:
        return {"picked": False, "path": None, "available": False, "message": "Folder picker could not be started."}
    except subprocess.TimeoutExpired:
        return {"picked": False, "path": None, "available": True, "message": "Folder picker timed out."}
    if proc.returncode != 0:
        return {
            "picked": False,
            "path": None,
            "available": False,
            "message": "The native folder picker is not available here. Type the full folder path instead.",
        }
    chosen = (proc.stdout or "").strip().splitlines()
    path = chosen[-1].strip() if chosen else ""
    if not path:
        return {"picked": False, "path": None, "available": True, "message": "No folder was selected."}
    return {"picked": True, "path": path, "available": True, "message": "Folder selected."}
