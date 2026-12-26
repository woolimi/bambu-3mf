"""What a script needs before anything else, or what to install."""
import sys
import sysconfig
import warnings
from pathlib import Path

if sys.version_info < (3, 9):
    raise SystemExit(f"Python 3.9 or newer is needed, this is {sys.version.split()[0]}: run the script with a newer one")
try:
    import numpy as np  # noqa: F401
except ImportError:
    if sys.prefix == sys.base_prefix and (Path(sysconfig.get_path("stdlib")) / "EXTERNALLY-MANAGED").is_file():
        raise SystemExit("numpy is missing, and this Python takes no packages of its own. Make an environment beside "
                         f"your work and run the script with it:\n  {sys.executable} -m venv .venv\n"
                         "  .venv/bin/python -m pip install numpy\n  .venv/bin/python <this script> ...") from None
    raise SystemExit(f"numpy is missing. Install it, then run the script again:\n  \"{sys.executable}\" -m pip install "
                     "numpy") from None
# numpy 2.0 on a Mac warns of a division or an overflow in products of plain finite numbers
warnings.filterwarnings("ignore", ".* encountered in matmul", RuntimeWarning)
for stream in (sys.stdout, sys.stderr):
    # a Windows console may lack the characters of a part's name
    if hasattr(stream, "reconfigure"):
        stream.reconfigure(errors="replace")
