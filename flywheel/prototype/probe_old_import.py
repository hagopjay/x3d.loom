#!/usr/bin/env python3
"""The signal, run for real: does the old import still work against this x3d_mcp checkout?
Prints SIGNAL_REPRODUCED and exits 1 only when the named package is what is missing. Anything else is an error (2)."""
import sys
sys.path.insert(0, sys.argv[1] + "/src")
try:
    from validation.validate import validate_xml
except ModuleNotFoundError as e:
    if e.name == "validation": print("SIGNAL_REPRODUCED: No module named 'validation'"); sys.exit(1)
    print("error:", e); sys.exit(2)
print("old import still works"); sys.exit(0)
