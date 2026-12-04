"""A Linux computer that is not there: the fake Mac of mac_help.py with Linux's tools in place of Apple's and
Homebrew's. A package manager is a program on PATH and nothing more, since setup never runs one: it only names the line
that would. Anything setup starts that this computer does not have (xcode-select, brew, launchctl, sudo) fails the test.
systemd is the fake's too: `loaded` is whether usage-watch's timer runs, and `systemctl --user` only changes that.
"""
import os

import pytest

from engine_help import home  # noqa: F401
from mac_help import ALL_STEPS, Mac
from orchi import system
from orchi.usage import TIMER, unit_dir

MAC_ONLY = ["Developer tools", "Homebrew", "GitHub CLI", "terminal-notifier", "Node"]
LINUX_STEPS = [n for n in ALL_STEPS if n not in MAC_ONLY]
LINUX_STEPS.insert(LINUX_STEPS.index("agent-browser"), "System packages")


class Linux(Mac):
    def __init__(self, home, tmp_path, monkeypatch):
        super().__init__(home, tmp_path, monkeypatch)
        self.platform = "linux"
        self.npm_prefix = ""

    def run(self, argv, input=None, timeout=None, env=None, interactive=False):
        name = os.path.basename(os.fspath(argv[0]))
        if name in ("xcode-select", "brew", "launchctl", "security", "sudo", "pacman", "apt-get", "dnf"):
            raise AssertionError(f"setup started {list(argv)} on Linux")
        if name == "systemctl":
            self.calls.append(("systemctl", *map(os.fspath, argv[1:])))
            return self.systemctl([os.fspath(a) for a in argv])
        return super().run(argv, input=input, timeout=timeout, env=env, interactive=interactive)

    def systemctl(self, argv):
        assert argv[1] == "--user", argv
        if argv[2] == "daemon-reload":
            return system.Result(0, "")
        if argv[2] == "restart":
            if not (unit_dir() / argv[3]).is_file():
                return system.Result(5, f"Failed to restart {argv[3]}: Unit {argv[3]} not found.")
            self.loaded = argv[3] == TIMER or self.loaded
            return system.Result(0, "")
        if argv[2] == "stop":
            if not self.loaded:
                return system.Result(5, f"Failed to stop {argv[3]}: Unit {argv[3]} not loaded.")
            self.loaded = False
            return system.Result(0, "")
        raise AssertionError(argv)

    def usage_watch(self, argv, done):
        found = super().usage_watch(argv, done)
        return system.Result(found.returncode, found.stdout.replace("launch agent not loaded", "timer not running"))

    def packages(self, manager="pacman", node=22):
        """git, gh, node, npm, python3 and notify-send in place, and the package manager on PATH."""
        for name in ("git", "gh", "npm", "python3", "notify-send"):
            self.executable(self.bin / name)
        if manager:
            self.executable(self.bin / manager)
        self.node(node)

    def everything(self):
        super().everything()
        for name in ("brew", "terminal-notifier"):
            (self.bin / name).unlink()
        (self.home / "Applications" / "Herdr.app").rmdir()
        (self.home / "Applications").rmdir()
        self.packages()


@pytest.fixture
def linux(home, tmp_path, monkeypatch):
    monkeypatch.delenv("CLAUDE_CONFIG_DIR", raising=False)
    return Linux(home, tmp_path, monkeypatch)
