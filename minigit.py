"""Backward-compatible entry point delegating to the modular `minigit` package.

Run with:
    python3 minigit.py <command>
or:
    python3 main.py <command>
"""

from minigit.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
