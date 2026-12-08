"""Write the output of the commands in UTF-8 (issue #73).

On Windows, when a command does not write to a terminal but to another
program (Claude Code reads it through a pipe), Python uses the code page of
the system, such as `cp1252`. Claude Code reads UTF-8, so accents came out
broken: `exp�rience`. Every command calls `use_utf8_output()` first.

A terminal is not affected: Python already writes accents correctly there.
"""

import sys


def use_utf8_output() -> None:
    """Write `print()` and error messages in UTF-8, whatever the system."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8")
