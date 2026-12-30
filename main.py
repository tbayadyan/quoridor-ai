"""Starts the Quoridor AI application:  python main.py"""

import sys

if sys.version_info < (3, 8):
    sys.exit("Please use Python 3.8 or newer.")

try:
    import tkinter  # noqa: F401
except ImportError:
    sys.exit("Tkinter is missing. On Windows and macOS it comes with the installer from "
             "python.org. On Linux install it with:  sudo apt install python3-tk")

from quoridor.gui.app import main

if __name__ == "__main__":
    main()
