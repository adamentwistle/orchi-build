"""scripts/herdr-dev, the private test window, with a fake Herdr app and a fake orchi. HOME is a scratch folder, so
nothing reaches the real app, its homes or the real Orchi settings."""
import os
import shutil
import subprocess
import time
from pathlib import Path

import pytest

from conftest import ROOT

SCRIPT = ROOT / "scripts" / "herdr-dev"

pytestmark = pytest.mark.skipif(shutil.which("bash") is None, reason="herdr-dev is a bash script")

# Logs every call with the Orchi variables it was given, and answers status as a running window does.
FAKE_APP = """#!/bin/sh
echo "app $* | settings=$ORCHI_SETTINGS | appbin=$ORCHI_APP_BIN" >> "$MARKS/app.log"
case "$1" in
  status) echo '{"layout": "orchi", "errors": []}'; exit "${FAKE_STATUS_RC:-0}" ;;
  do) echo '{"ok": true}' ;;
esac
exit 0
"""

# Orchi when a step needs a terminal to answer: it says so and exits 1.
FAKE_ORCHI = """import os, sys
open(os.path.join(os.environ["MARKS"], "orchi.log"), "a").write("settings=" + os.environ.get("ORCHI_SETTINGS", "") + "\\n")
print("Needs you: Ticket sources.")
sys.exit(int(os.environ.get("FAKE_ORCHI_RC", "1")))
"""


@pytest.fixture
def world(tmp_path):
    home, marks, repo, tools = (tmp_path / n for n in ("home", "marks", "repo", "tools"))
    for d in (home / ".local" / "bin", marks, repo / "src" / "orchi", repo / "bin", tools):
        d.mkdir(parents=True)
    app = home / ".local" / "bin" / "herdr-app"
    app.write_text(FAKE_APP)
    app.chmod(0o755)
    (repo / "src" / "orchi" / "__init__.py").write_text("")
    (repo / "src" / "orchi" / "__main__.py").write_text(FAKE_ORCHI)
    wrapper = repo / "bin" / "orchi-hc"
    wrapper.write_text('#!/bin/sh\necho "checkout orchi-hc $*"\n')
    wrapper.chmod(0o755)
    # No front app to hand focus back to, so the test never brings a real app forward.
    lsappinfo = tools / "lsappinfo"
    lsappinfo.write_text("#!/bin/sh\nexit 0\n")
    lsappinfo.chmod(0o755)
    env = {
        "HOME": str(home), "MARKS": str(marks), "PATH": f"{tools}:{home}/.local/bin:/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin",
        "ORCHI_SETTINGS": str(tmp_path / "callers-settings.json"), "ORCHI_APP_BIN": str(tmp_path / "callers-app-bin"),
        "CLAUDE_CONFIG_DIR": str(tmp_path / "callers-profile"), "LEGWORK_DIR": str(tmp_path / "callers-tracker"),
    }
    return {"home": home, "marks": marks, "repo": repo, "env": env}


def run(world, *args):
    return subprocess.run(["bash", str(SCRIPT), *args], env=world["env"], capture_output=True, text=True, timeout=60)


def window(world, slug="t"):
    return world["home"] / ".config" / "hd" / slug


def wait_for_open(world):
    """The window's own line, which the app writes from the background after `up` has returned."""
    log = world["marks"] / "app.log"
    for _ in range(100):
        opened = [l for l in log.read_text().splitlines() if l.startswith("app  |")] if log.exists() else []
        if opened:
            return opened
        time.sleep(0.05)
    return []


def test_up_dresses_the_window_when_a_step_needs_a_terminal(world):
    r = run(world, "up", "t", str(world["repo"]))
    assert "Needs you: Ticket sources." in r.stdout + r.stderr
    log = (world["marks"] / "app.log").read_text()
    assert 'do layout.switch {"name":"orchi"}' in log
    assert r.returncode == 1


def test_run_uses_the_windows_own_settings_and_launcher(world):
    run(world, "up", "t", str(world["repo"]))
    r = run(world, "run", "t", "env")
    lines = r.stdout.splitlines()
    assert f"ORCHI_SETTINGS={window(world)}/orchi-settings.json" in lines
    assert f"ORCHI_APP_BIN={window(world)}/orchi-app" in lines
    assert not [l for l in lines if l.startswith("LEGWORK_DIR=")]


def test_the_window_and_the_install_get_the_windows_settings(world):
    run(world, "up", "t", str(world["repo"]))
    opened = wait_for_open(world)
    assert opened == [f"app  | settings={window(world)}/orchi-settings.json | appbin={window(world)}/orchi-app"]
    assert (world["marks"] / "orchi.log").read_text() == f"settings={window(world)}/orchi-settings.json\n"


def test_the_launcher_runs_the_checkout_under_test(world):
    run(world, "up", "t", str(world["repo"]))
    r = subprocess.run([str(window(world) / "orchi-app" / "orchi-hc"), "agent", "list"], capture_output=True, text=True)
    assert r.stdout == "checkout orchi-hc agent list\n"


def test_the_launcher_follows_install_to_another_checkout(world, tmp_path):
    run(world, "up", "t", str(world["repo"]))
    other = tmp_path / "other checkout"
    shutil.copytree(world["repo"], other)
    (other / "bin" / "orchi-hc").write_text('#!/bin/sh\necho "other orchi-hc $*"\n')
    run(world, "install", "t", str(other))
    r = subprocess.run([str(window(world) / "orchi-app" / "orchi-hc"), "x"], capture_output=True, text=True)
    assert r.stdout == "other orchi-hc x\n"


def test_up_fails_when_the_launcher_cannot_be_written(world):
    window(world).mkdir(parents=True)
    (window(world) / "orchi-app").write_text("in the way")
    world["env"]["FAKE_ORCHI_RC"] = "0"
    assert run(world, "up", "t", str(world["repo"])).returncode != 0
    assert run(world, "install", "t", str(world["repo"])).returncode != 0


def test_a_checkout_path_with_a_quote_still_reaches_its_launcher(world, tmp_path):
    odd = tmp_path / "it's here"
    shutil.copytree(world["repo"], odd)
    run(world, "install", "t", str(odd))
    r = subprocess.run([str(window(world) / "orchi-app" / "orchi-hc"), "x"], capture_output=True, text=True)
    assert r.stdout == "checkout orchi-hc x\n", r.stderr


def test_a_session_starts_in_the_login_shell_when_it_is_bash_or_zsh_and_else_in_bash(world):
    run(world, "up", "t", str(world["repo"]))
    for shell, want in (("/bin/bash", "/bin/bash"), ("/usr/bin/fish", "bash")):
        world["env"]["SHELL"] = shell
        run(world, "session", "t", "/tmp")
        line = [l for l in (world["marks"] / "app.log").read_text().splitlines() if "space.new" in l][-1]
        assert f'"argv": ["{want}", "-ic", "claude --model haiku --effort low"]' in line


def test_with_no_app_in_the_home_it_uses_the_one_on_path(world, tmp_path):
    other = tmp_path / "system-bin"
    other.mkdir()
    (world["home"] / ".local" / "bin" / "herdr-app").rename(other / "herdr-app")
    world["env"]["PATH"] = f"{other}:{world['env']['PATH']}"
    world["env"]["FAKE_ORCHI_RC"] = "0"
    assert run(world, "up", "t", str(world["repo"])).returncode == 0


def test_up_fails_when_the_window_does_not_answer_after_a_clean_install(world):
    world["env"]["FAKE_ORCHI_RC"] = "0"
    assert run(world, "up", "t", str(world["repo"])).returncode == 0
    world["env"]["FAKE_STATUS_RC"] = "1"
    assert run(world, "up", "t", str(world["repo"])).returncode != 0
