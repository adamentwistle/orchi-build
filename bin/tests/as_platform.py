"""Run a bin/ script in a subprocess as if on another platform.

The scripts choose their macOS or Linux path from sys.platform when they load, so this sets it first, then runs the
script as __main__. Some standard modules read sys.platform as they load (urllib.request wants macOS's _scproxy), so
the ones the scripts use are imported before the change and behave as on the host.
"""
import sys

PRELOAD = ("datetime", "fcntl", "glob", "hashlib", "importlib.machinery", "importlib.util", "json", "math", "os",
           "pathlib", "re", "runpy", "shlex", "shutil", "signal", "subprocess", "time", "urllib.request", "uuid",
           "xml.sax.saxutils")

SHIM = (f"import sys, {', '.join(PRELOAD)}\n"
        "sys.platform = sys.argv.pop(1)\n"
        "sys.argv.pop(0)\n"
        "runpy.run_path(sys.argv[0], run_name='__main__')\n")


def argv(platform, script, *args):
    """A command line that runs script with sys.platform set to platform."""
    return [sys.executable, "-c", SHIM, platform, str(script), *args]
