"""Setup on Linux: the same steps as on a Mac, less Apple's and Homebrew's, with the system's own packages checked and
never installed, since that takes sudo. Every program and download is the fake Linux's (linux_help.py)."""
import pytest

from engine_help import home  # noqa: F401
from linux_help import LINUX_STEPS, linux  # noqa: F401
from mac_help import run_orchi, states
from orchi import steps


def detail(report, name):
    return next(s["detail"] for s in report["steps"] if s["name"] == name)


def test_linux_runs_the_mac_steps_less_apples_and_homebrews_with_the_system_packages_first():
    assert [s.name for s in steps.steps("linux")] == LINUX_STEPS


def test_a_linux_computer_with_everything_is_all_set_and_starts_nothing_of_a_macs(linux, home):
    linux.everything()
    linux.settings(sources=["legwork"], claude_dir="~/.claude", linear={"teams": [], "projects": []})
    code, report, _ = run_orchi()
    assert code == 0, report["summary"]
    assert [s["name"] for s in report["steps"]] == LINUX_STEPS
    assert not [q for q in linux.asked if q.startswith("Install")]
    linux.asked.clear()
    code, again, _ = run_orchi()
    assert code == 0 and again["summary"] == "All set." and linux.asked == []
    code, doctor, _ = run_orchi("doctor")
    assert code == 0 and doctor["summary"] == "All set."


def test_missing_packages_are_named_with_the_one_line_that_installs_them_and_nothing_is_run_or_asked(linux, home):
    linux.executable(linux.bin / "pacman")
    code, report, _ = run_orchi("doctor")
    assert code == 1
    assert states(report)["System packages"] == "broken"
    assert detail(report, "System packages") == (
        "missing git, gh, node, npm, python3 and notify-send: "
        "run sudo pacman -S --needed git github-cli nodejs npm python libnotify")
    assert "System packages" in report["summary"]


@pytest.mark.parametrize("manager, line", [
    ("apt-get", "run sudo apt-get install gh libnotify-bin"),
    ("dnf", "run sudo dnf install gh libnotify"),
    (None, "install them with your system's package manager"),
])
def test_the_line_is_the_package_managers_own(linux, home, manager, line):
    linux.packages(manager=manager)
    for name in ("gh", "notify-send"):
        (linux.bin / name).unlink()
    code, report, _ = run_orchi("doctor")
    assert detail(report, "System packages") == f"missing gh and notify-send: {line}"


def test_a_node_too_old_is_named_with_its_version_and_the_line_that_updates_it(linux, home):
    linux.packages(node=18)
    code, report, _ = run_orchi("doctor")
    found = detail(report, "System packages")
    assert "is version 18, and Orchi needs 22 or later" in found
    assert found.endswith("; run sudo pacman -S --needed nodejs")


def test_a_github_command_the_settings_name_is_looked_for_and_never_offered_as_a_package(linux, home):
    linux.packages()
    (linux.bin / "gh").unlink()
    linux.settings(github={"command": "gh-personal"})
    code, report, _ = run_orchi("doctor")
    assert detail(report, "System packages") == "gh-personal is not on PATH"
    linux.executable(linux.bin / "gh-personal")
    code, report, _ = run_orchi("doctor")
    assert states(report)["System packages"] == "ok"


def test_a_fresh_linux_computer_installs_the_makers_own_tools_after_a_yes_and_leaves_the_packages_to_the_user(linux, home):
    linux.packages()
    code, report, _ = run_orchi()
    assert states(report)["System packages"] == "ok"
    assert {"Install agent-browser?", "Install Claude Code?", "Install Herdr app?", "Install Herdr core?"} <= set(linux.asked)
    for url in ("https://claude.ai/install.sh", "https://releases.herdr.dev/app/install.sh",
                "https://releases.herdr.dev/core/install.sh"):
        assert url in linux.pages
    assert all(states(report)[n] in ("ok", "fixed") for n in ("agent-browser", "Claude Code", "Herdr app", "Herdr core"))


def test_without_npm_agent_browser_says_it_needs_node(linux, home):
    linux.packages()
    (linux.bin / "npm").unlink()
    code, report, _ = run_orchi()
    assert detail(report, "agent-browser") == "needs Node"


def npm_installs(linux):
    return [c for c in linux.calls if c[0] == "npm" and c[1:3] == ("install", "-g")]


def test_agent_browser_goes_under_local_when_only_root_can_write_npms_global_folder(linux, home, tmp_path):
    # Node from pacman or apt keeps global packages in /usr/lib/node_modules, and setup never runs sudo.
    linux.packages()
    system_prefix = tmp_path / "usr"
    (system_prefix / "lib" / "node_modules").mkdir(parents=True)
    (system_prefix / "lib" / "node_modules").chmod(0o555)
    linux.npm_prefix = str(system_prefix)
    try:
        run_orchi()
    finally:
        (system_prefix / "lib" / "node_modules").chmod(0o755)
    [installed] = npm_installs(linux)
    assert installed[-3:] == ("agent-browser", "--prefix", str(home / ".local"))


def test_agent_browser_stays_in_npms_global_folder_when_the_user_can_write_it(linux, home, tmp_path):
    # Node from nvm, mise or fnm keeps its global folder in the home.
    linux.packages()
    (tmp_path / "node" / "lib" / "node_modules").mkdir(parents=True)
    linux.npm_prefix = str(tmp_path / "node")
    run_orchi()
    assert npm_installs(linux) == [("npm", "install", "-g", "agent-browser")]


def test_without_git_the_plugins_say_they_need_it(linux, home):
    # Claude Code clones a marketplace with git, and without it blames the marketplace instead.
    linux.packages()
    (linux.bin / "git").unlink()
    code, report, _ = run_orchi()
    assert detail(report, "Planning skills") == "needs git"
    assert detail(report, "Legwork") == "needs git"
    assert not [c for c in linux.calls if c[:3] == ("claude", "plugin", "install")]
