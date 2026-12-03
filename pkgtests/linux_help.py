"""A Linux computer that is not there: the fake Mac of mac_help.py with Linux's tools in place of Apple's and
Homebrew's. A package manager is a program on PATH and nothing more, since setup never runs one: it only names the line
that would. Anything setup starts that this computer does not have (xcode-select, brew, launchctl, sudo) fails the test.
"""
import pytest

from engine_help import home  # noqa: F401
from mac_help import ALL_STEPS, Mac

MAC_ONLY = ["Developer tools", "Homebrew", "GitHub CLI", "terminal-notifier", "Node", "usage-watch"]
LINUX_STEPS = [n for n in ALL_STEPS if n not in MAC_ONLY]
LINUX_STEPS.insert(LINUX_STEPS.index("agent-browser"), "System packages")


class Linux(Mac):
    def __init__(self, home, tmp_path, monkeypatch):
        super().__init__(home, tmp_path, monkeypatch)
        self.platform = "linux"

    def run(self, argv, input=None, timeout=None, env=None, interactive=False):
        import os
        name = os.path.basename(os.fspath(argv[0]))
        if name in ("xcode-select", "brew", "launchctl", "security", "sudo", "pacman", "apt-get", "dnf"):
            raise AssertionError(f"setup started {list(argv)} on Linux")
        return super().run(argv, input=input, timeout=timeout, env=env, interactive=interactive)

    def packages(self, manager="pacman", node=22):
        """git, gh, node, npm and notify-send in place, and the package manager on PATH."""
        for name in ("git", "gh", "npm", "notify-send"):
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
