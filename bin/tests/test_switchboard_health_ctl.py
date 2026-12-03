"""Tests for bin/switchboard-health-ctl.

launchctl is a stub on PATH that records every call and answers `print`,
`bootstrap` and `bootout` with exit codes each test sets. systemctl is a
stub too, recording to its own file. claude is a stub file the script only
has to find. The script runs as on macOS unless a test says linux, whatever
runs the tests. HOME is a temp directory, so nothing
touches the real ~/Library/LaunchAgents or switchboard folder. The dry run is
the real switchboard-health on /usr/bin/python3, pointed at the temp state
directory, where it finds no state file and does nothing.
"""
import json
import os
import plistlib
import subprocess
import sys
from pathlib import Path

import pytest

import as_platform

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "switchboard-health-ctl"
ORCHI = HERE.parent.parent
LABEL = "orchi.switchboard-health"
UNIT = "orchi-switchboard-health"
DOMAIN = f"gui/{os.getuid()}"

LAUNCHCTL = """#!{python}
import json, sys
args = sys.argv[1:]
with open({calls!r}, "a") as f:
    f.write(json.dumps(args) + "\\n")
cfg = json.load(open({cfg!r}))
rc = cfg.get(args[0], 0)
if rc:
    print(cfg.get("error", "launchctl failed"), file=sys.stderr)
elif args[0] == "print":
    print("gui/501/orchi.switchboard-health = {{\\n\\tstate = waiting\\n}}")
sys.exit(rc)
"""

SYSTEMCTL = """#!{python}
import json, sys
args = sys.argv[1:]
with open({calls!r}, "a") as f:
    f.write(json.dumps(args) + "\\n")
cfg = json.load(open({cfg!r})).get("systemctl", {{}})
rc = cfg.get(args[1], 0) if args[:1] == ["--user"] else 2
if rc:
    print(cfg.get("error", "systemctl failed"), file=sys.stderr)
sys.exit(rc)
"""


class Env:
    def __init__(self, tmp_path):
        self.home = tmp_path / "home"
        self.home.mkdir()
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        self.state_dir = self.home / ".claude" / "switchboard"
        self.calls_file = tmp_path / "calls.jsonl"
        self.cfg_file = tmp_path / "cfg.json"
        self.cfg_file.write_text("{}")
        stub = self.bin / "launchctl"
        stub.write_text(LAUNCHCTL.format(python=sys.executable, calls=str(self.calls_file),
                                         cfg=str(self.cfg_file)))
        stub.chmod(0o755)
        self.systemctl_file = tmp_path / "systemctl.jsonl"
        stub = self.bin / "systemctl"
        stub.write_text(SYSTEMCTL.format(python=sys.executable, calls=str(self.systemctl_file),
                                         cfg=str(self.cfg_file)))
        stub.chmod(0o755)
        self.launcher = self.home / ".local" / "libexec" / "orchi-app" / "herdr"
        self.launcher.parent.mkdir(parents=True)
        self.launcher.write_text("#!/bin/sh\n")
        self.launcher.chmod(0o755)

    def configure(self, **cfg):
        self.cfg_file.write_text(json.dumps(cfg))

    def add_claude(self, where=None):
        d = where or self.bin
        d.mkdir(parents=True, exist_ok=True)
        c = d / "claude"
        c.write_text("#!/bin/sh\n")
        c.chmod(0o755)
        return d

    def run(self, *args, settings=None, platform="darwin"):
        env = {"PATH": f"{self.bin}:/usr/bin:/bin", "HOME": str(self.home)}
        if settings is not None:
            env["ORCHI_SETTINGS"] = str(settings)
        done = subprocess.run(as_platform.argv(platform, SCRIPT, *args), capture_output=True,
                              text=True, env=env, timeout=60)
        return done.returncode, done.stdout, done.stderr

    def linux(self, *args, settings=None):
        return self.run(*args, settings=settings, platform="linux")

    def systemctl_calls(self):
        """systemctl's arguments after --user, one list per call."""
        if not self.systemctl_file.exists():
            return []
        return [json.loads(l)[1:] for l in self.systemctl_file.read_text().splitlines() if l.strip()]

    def unit(self, kind, state_dir=None):
        return (state_dir or self.state_dir) / f"{UNIT}.{kind}"

    def calls(self):
        if not self.calls_file.exists():
            return []
        return [json.loads(l) for l in self.calls_file.read_text().splitlines() if l.strip()]

    @property
    def plist(self):
        return self.state_dir / f"{LABEL}.plist"

    @property
    def old_plist(self):
        return self.home / "Library" / "LaunchAgents" / f"{LABEL}.plist"


@pytest.fixture
def ctl(tmp_path):
    return Env(tmp_path)


# on

def test_on_renders_the_plist_into_the_state_dir_and_bootstraps_it(ctl):
    ctl.configure(**{"print": 113})  # not loaded
    claude_dir = ctl.add_claude()
    rc, out, err = ctl.run("on")
    assert rc == 0, err
    assert ctl.plist.exists()
    plist = plistlib.loads(ctl.plist.read_bytes())
    assert plist["Label"] == LABEL
    assert plist["ProgramArguments"] == ["/usr/bin/python3", str(ORCHI / "bin" / "switchboard-health"),
                                         "--once"]
    assert plist["EnvironmentVariables"]["PATH"].split(":")[:4] == [
        str(ctl.home / ".local" / "libexec" / "orchi-app"), str(ctl.home / ".local" / "bin"),
        "/opt/homebrew/bin", str(claude_dir)]
    assert "ORCHI_HERDR" not in plist["EnvironmentVariables"]
    assert "ORCHI_HERDR" not in ctl.plist.read_text()
    assert plist["StandardOutPath"] == str(ctl.state_dir / "health.out.log")
    assert plist["StandardErrorPath"] == str(ctl.state_dir / "health.err.log")
    assert "@" not in ctl.plist.read_text().split("-->", 1)[1]
    assert ["bootstrap", DOMAIN, str(ctl.plist)] in ctl.calls()


def test_on_creates_the_state_dir(ctl):
    ctl.configure(**{"print": 113})
    ctl.add_claude()
    assert not ctl.state_dir.exists()
    rc, _, err = ctl.run("on")
    assert rc == 0, err
    assert ctl.state_dir.is_dir()


def test_on_shows_the_dry_run_before_it_bootstraps(ctl):
    ctl.configure(**{"print": 113})
    ctl.add_claude()
    rc, out, err = ctl.run("on")
    assert rc == 0, err
    # The dry run is the real script; with no state file it notes that and sends nothing.
    assert "no state file" in out
    assert not (ctl.state_dir / "health.jsonl").exists()
    assert out.index("no state file") < out.index("switched on")


def test_on_with_state_dir_flag_uses_it_everywhere(ctl, tmp_path):
    ctl.configure(**{"print": 113})
    ctl.add_claude()
    other = tmp_path / "elsewhere"
    rc, _, err = ctl.run("on", "--state-dir", str(other))
    assert rc == 0, err
    plist = other / f"{LABEL}.plist"
    assert plist.exists()
    assert not ctl.plist.exists()
    assert plistlib.loads(plist.read_bytes())["StandardOutPath"] == str(other / "health.out.log")
    assert ["bootstrap", DOMAIN, str(plist)] in ctl.calls()


def test_on_never_writes_to_library_launchagents(ctl):
    ctl.configure(**{"print": 113})
    ctl.add_claude()
    rc, _, err = ctl.run("on")
    assert rc == 0, err
    assert not (ctl.home / "Library" / "LaunchAgents").exists()


def test_on_when_already_loaded_says_so_and_changes_nothing(ctl):
    ctl.configure(**{"print": 0})
    ctl.add_claude()
    rc, out, _ = ctl.run("on")
    assert rc == 0
    assert "already on" in out
    assert [c[0] for c in ctl.calls()] == ["print"]
    assert not ctl.plist.exists()


def test_on_finds_claude_under_nvm_when_it_is_not_on_path(ctl):
    ctl.configure(**{"print": 113})
    nvm = ctl.add_claude(ctl.home / ".nvm" / "versions" / "node" / "v20.20.0" / "bin")
    rc, _, err = ctl.run("on")
    assert rc == 0, err
    path = plistlib.loads(ctl.plist.read_bytes())["EnvironmentVariables"]["PATH"]
    assert path.split(":")[3] == str(nvm)


def test_on_prefers_the_newest_nvm_node(ctl):
    ctl.configure(**{"print": 113})
    ctl.add_claude(ctl.home / ".nvm" / "versions" / "node" / "v18.2.0" / "bin")
    new = ctl.add_claude(ctl.home / ".nvm" / "versions" / "node" / "v20.20.0" / "bin")
    rc, _, err = ctl.run("on")
    assert rc == 0, err
    path = plistlib.loads(ctl.plist.read_bytes())["EnvironmentVariables"]["PATH"]
    assert path.split(":")[3] == str(new)


def test_on_without_claude_is_an_error_and_loads_nothing(ctl):
    ctl.configure(**{"print": 113})
    rc, out, err = ctl.run("on")
    assert rc == 1
    assert "claude" in err
    assert not any(c[0] == "bootstrap" for c in ctl.calls())
    assert not ctl.plist.exists()


def test_on_without_the_launcher_is_an_error_and_loads_nothing(ctl):
    # herdr would be the wrong Herdr, which shows no switchboard, so the job would start one.
    ctl.configure(**{"print": 113})
    ctl.add_claude()
    ctl.launcher.unlink()
    rc, _, err = ctl.run("on")
    assert rc == 1
    assert "launcher" in err
    assert "run orchi to write it" in err
    assert "herdr-build" not in err
    assert not [c for c in ctl.calls() if c[0] == "bootstrap"]


def test_on_gives_the_dry_run_the_same_herdr_as_the_job(ctl):
    # A state file gives the dry run something to ask herdr, and the launcher records it.
    ctl.configure(**{"print": 113})
    ctl.add_claude()
    seen = ctl.home / "seen"
    ctl.launcher.write_text(f"""#!/bin/sh
echo "$*" >> {seen}
echo '{{"result": {{"agents": []}}}}'
""")
    ctl.state_dir.mkdir(parents=True)
    (ctl.state_dir / "state.md").write_text("# switchboard state\n## watching\n")
    assert ctl.run("on")[0] == 0
    assert seen.read_text().splitlines()[0] == "agent list"


def test_on_without_orchi_settings_renders_no_settings_entry(ctl):
    ctl.configure(**{"print": 113})
    ctl.add_claude()
    assert ctl.run("on")[0] == 0
    plist = plistlib.loads(ctl.plist.read_bytes())
    assert "ORCHI_SETTINGS" not in plist["EnvironmentVariables"]
    assert "ORCHI_SETTINGS" not in ctl.plist.read_text().split("-->", 1)[1]


def test_on_gives_the_job_the_same_orchi_settings_as_the_dry_run(ctl, tmp_path):
    # The settings move the switchboard folder; the job must watch the one the dry run checked.
    ctl.configure(**{"print": 113})
    ctl.add_claude()
    profile = tmp_path / "profile"
    settings = tmp_path / "settings.json"
    settings.write_text(json.dumps({"claude_dir": str(profile)}))
    ctl.state_dir = profile / "switchboard"
    rc, out, err = ctl.run("on", settings=settings)
    assert rc == 0, err
    assert "no state file" in out
    plist = plistlib.loads(ctl.plist.read_bytes())
    assert plist["EnvironmentVariables"]["ORCHI_SETTINGS"] == str(settings)
    assert "ORCHI_HERDR" not in plist["EnvironmentVariables"]
    assert plist["StandardOutPath"] == str(profile / "switchboard" / "health.out.log")
    assert "@" not in ctl.plist.read_text().split("-->", 1)[1]


def test_on_reports_a_failed_bootstrap(ctl):
    ctl.configure(**{"print": 113, "bootstrap": 5, "error": "Bootstrap failed: 5: Input/output error"})
    ctl.add_claude()
    rc, out, err = ctl.run("on")
    assert rc == 1
    assert "Input/output error" in err
    assert "switched on" not in out


# off

def test_off_boots_out_the_job_when_loaded(ctl):
    ctl.configure(**{"print": 0})
    rc, out, err = ctl.run("off")
    assert rc == 0, err
    assert ["bootout", f"{DOMAIN}/{LABEL}"] in ctl.calls()
    assert "switched off" in out


def test_off_when_not_loaded_says_so_and_exits_0(ctl):
    ctl.configure(**{"print": 113})
    rc, out, _ = ctl.run("off")
    assert rc == 0
    assert "already off" in out
    assert not any(c[0] == "bootout" for c in ctl.calls())


def test_off_reports_a_failed_bootout(ctl):
    ctl.configure(**{"print": 0, "bootout": 36, "error": "Boot-out failed: 36"})
    rc, out, err = ctl.run("off")
    assert rc == 1
    assert "Boot-out failed" in err


# status

def log_line(**over):
    rec = {"time": "2026-10-10T19:20:05+0100", "switchboard": {"pane": "w1:p1", "status": "idle"},
           "observed": [], "actions": [], "cleared": [], "notes": [], "errors": []}
    rec.update(over)
    return json.dumps(rec, sort_keys=True)


def test_status_loaded_with_a_quiet_last_pass(ctl):
    ctl.configure(**{"print": 0})
    ctl.state_dir.mkdir(parents=True)
    (ctl.state_dir / "health.jsonl").write_text(log_line(time="2026-10-10T19:10:00+0100") + "\n"
                                                + log_line() + "\n")
    rc, out, err = ctl.run("status")
    assert rc == 0, err
    assert "on" in out.splitlines()[0]
    assert "2026-10-10 19:20" in out
    assert "no alerts" in out


def test_status_names_the_alerts_of_the_last_pass(ctl):
    ctl.configure(**{"print": 0})
    ctl.state_dir.mkdir(parents=True)
    (ctl.state_dir / "health.jsonl").write_text(log_line(
        observed=[{"repo": "/r/birch", "pane": "w1:p2", "condition": "stall", "count": 2}],
        actions=[{"kind": "prompt", "ok": True}],
        errors=["herdr agent list failed"]) + "\n")
    rc, out, _ = ctl.run("status")
    assert rc == 0
    assert "1 alert" in out
    assert "stall" in out
    assert "herdr agent list failed" in out


def test_status_not_loaded(ctl):
    ctl.configure(**{"print": 113})
    rc, out, _ = ctl.run("status")
    assert rc == 0
    assert "off" in out.splitlines()[0]


def test_status_without_a_log_says_no_pass_yet(ctl):
    ctl.configure(**{"print": 0})
    rc, out, _ = ctl.run("status")
    assert rc == 0
    assert "no pass" in out


def test_status_survives_a_torn_last_line(ctl):
    ctl.configure(**{"print": 0})
    ctl.state_dir.mkdir(parents=True)
    (ctl.state_dir / "health.jsonl").write_text(log_line() + "\n" + '{"time": "2026-10')
    rc, out, _ = ctl.run("status")
    assert rc == 0
    assert "unreadable" in out


# the old login-time plist

def test_on_warns_about_the_old_login_plist_and_never_deletes_it(ctl):
    ctl.configure(**{"print": 113})
    ctl.add_claude()
    ctl.old_plist.parent.mkdir(parents=True)
    ctl.old_plist.write_text("old")
    rc, out, err = ctl.run("on")
    assert rc == 0, err
    text = out + err
    assert "at login" in text
    assert f"rm {ctl.old_plist}" in text
    assert ctl.old_plist.read_text() == "old"


def test_status_warns_about_the_old_login_plist(ctl):
    ctl.configure(**{"print": 113})
    ctl.old_plist.parent.mkdir(parents=True)
    ctl.old_plist.write_text("old")
    rc, out, err = ctl.run("status")
    assert rc == 0
    assert "at login" in out + err
    assert f"rm {ctl.old_plist}" in out + err
    assert ctl.old_plist.exists()


def test_off_does_not_warn_or_delete(ctl):
    ctl.configure(**{"print": 113})
    ctl.old_plist.parent.mkdir(parents=True)
    ctl.old_plist.write_text("old")
    rc, out, err = ctl.run("off")
    assert rc == 0
    assert ctl.old_plist.exists()


def test_no_warning_without_an_old_plist(ctl):
    ctl.configure(**{"print": 113})
    rc, out, err = ctl.run("status")
    assert "at login" not in out + err


# usage

def test_help_runs_on_this_python():
    done = subprocess.run(["/usr/bin/python3", str(SCRIPT), "--help"], capture_output=True, text=True)
    assert done.returncode == 0
    assert "on" in done.stdout + done.stderr


def test_no_command_is_a_usage_error(ctl):
    rc, out, err = ctl.run()
    assert rc == 2
    assert "Usage" in err


def test_unknown_command_is_a_usage_error(ctl):
    rc, out, err = ctl.run("restart")
    assert rc == 2
    assert not ctl.calls()


def test_script_is_executable():
    assert os.access(SCRIPT, os.X_OK)


# Linux: a systemd user timer in place of the launch agent.

def unit_fields(path):
    """{section: [(key, value), ...]} for a unit file, comments left out."""
    fields, section = {}, None
    for line in path.read_text().splitlines():
        if not line.strip() or line.startswith("#"):
            continue
        if line.startswith("["):
            section = line.strip("[]")
            fields[section] = []
        else:
            key, _, value = line.partition("=")
            fields[section].append((key, value))
    return fields


def linux_off(ctl, **more):
    """systemctl answers is-active with 3, as for an inactive unit."""
    ctl.configure(systemctl={"is-active": 3, **more})


def test_linux_on_renders_both_units_into_the_state_dir_links_them_and_starts_the_timer(ctl):
    linux_off(ctl)
    claude_dir = ctl.add_claude()
    rc, out, err = ctl.linux("on")
    assert rc == 0, err
    service = unit_fields(ctl.unit("service"))["Service"]
    assert ("ExecStart", f'"/usr/bin/python3" "{ORCHI / "bin" / "switchboard-health"}" "--once"') in service
    path = dict(v.strip('"').split("=", 1) for k, v in service if k == "Environment")["PATH"]
    assert path.split(":") == [
        str(ctl.home / ".local" / "libexec" / "orchi-app"), str(ctl.home / ".local" / "bin"),
        str(claude_dir), "/usr/local/bin", "/usr/bin", "/bin"]
    assert ("StandardOutput", f"append:{ctl.state_dir / 'health.out.log'}") in service
    assert ("StandardError", f"append:{ctl.state_dir / 'health.err.log'}") in service
    timer = unit_fields(ctl.unit("timer"))
    assert ("OnActiveSec", "0") in timer["Timer"] and ("OnUnitActiveSec", "5min") in timer["Timer"]
    assert ("Unit", f"{UNIT}.service") in timer["Timer"]
    for kind in ("service", "timer"):
        assert "@" not in ctl.unit(kind).read_text()
        assert "Install" not in unit_fields(ctl.unit(kind)), "nothing may start it at login"
    assert ctl.systemctl_calls() == [
        ["is-active", "--quiet", f"{UNIT}.timer"],
        ["link", str(ctl.unit("service")), str(ctl.unit("timer"))],
        ["daemon-reload"],
        ["start", f"{UNIT}.timer"]]
    assert ctl.calls() == [], "launchctl is the Mac's"
    assert "switched on" in out


def test_linux_on_shows_the_dry_run_before_it_starts_the_timer(ctl):
    linux_off(ctl)
    ctl.add_claude()
    rc, out, err = ctl.linux("on")
    assert rc == 0, err
    assert "no state file" in out and out.index("no state file") < out.index("switched on")
    assert not (ctl.state_dir / "health.jsonl").exists()


def test_linux_on_gives_the_job_the_same_orchi_settings_as_the_dry_run(ctl, tmp_path):
    linux_off(ctl)
    ctl.add_claude()
    settings = tmp_path / 'my "settings" 100%.json'
    settings.write_text("{}")
    rc, _, err = ctl.linux("on", settings=settings)
    assert rc == 0, err
    want = str(settings).replace("%", "%%").replace('"', '\\"')
    assert f'Environment="ORCHI_SETTINGS={want}"\n' in ctl.unit("service").read_text()


def test_linux_on_without_orchi_settings_writes_no_settings_line(ctl):
    linux_off(ctl)
    ctl.add_claude()
    assert ctl.linux("on")[0] == 0
    assert "ORCHI_SETTINGS" not in ctl.unit("service").read_text()


def test_linux_on_with_state_dir_flag_uses_it_everywhere(ctl, tmp_path):
    linux_off(ctl)
    ctl.add_claude()
    other = tmp_path / "elsewhere"
    rc, _, err = ctl.linux("on", "--state-dir", str(other))
    assert rc == 0, err
    assert not ctl.unit("service").exists()
    service = unit_fields(ctl.unit("service", other))["Service"]
    assert ("StandardOutput", f"append:{other / 'health.out.log'}") in service
    assert ["link", str(ctl.unit("service", other)), str(ctl.unit("timer", other))] in ctl.systemctl_calls()


def test_linux_on_when_already_active_says_so_and_changes_nothing(ctl):
    ctl.add_claude()
    rc, out, _ = ctl.linux("on")
    assert rc == 0 and "already on" in out
    assert ctl.systemctl_calls() == [["is-active", "--quiet", f"{UNIT}.timer"]]
    assert not ctl.unit("service").exists()


def test_linux_on_without_the_launcher_is_an_error_and_starts_nothing(ctl):
    linux_off(ctl)
    ctl.add_claude()
    ctl.launcher.unlink()
    rc, _, err = ctl.linux("on")
    assert rc == 1 and "launcher" in err
    assert [c[0] for c in ctl.systemctl_calls()] == ["is-active"]


@pytest.mark.parametrize("step", ["link", "daemon-reload", "start"])
def test_linux_on_reports_a_failed_step_and_goes_no_further(ctl, step):
    linux_off(ctl, **{step: 1, "error": f"Failed to {step}: boom"})
    ctl.add_claude()
    rc, out, err = ctl.linux("on")
    assert rc == 1
    assert f"systemctl --user {step} failed (exit 1): Failed to {step}: boom" in err
    assert "switched on" not in out
    done = [c[0] for c in ctl.systemctl_calls()]
    assert done[-1] == step and "enable" not in done


def test_linux_on_finds_claude_in_local_bin_before_nvm(ctl):
    linux_off(ctl)
    local = ctl.add_claude(ctl.home / ".local" / "bin")
    ctl.add_claude(ctl.home / ".nvm" / "versions" / "node" / "v20.20.0" / "bin")
    rc, _, err = ctl.linux("on")
    assert rc == 0, err
    assert f"{local}:{local}:/usr/local/bin" in ctl.unit("service").read_text()


def test_linux_on_without_claude_is_an_error_and_starts_nothing(ctl):
    linux_off(ctl)
    rc, _, err = ctl.linux("on")
    assert rc == 1 and "could not find claude" in err
    assert [c[0] for c in ctl.systemctl_calls()] == ["is-active"]


def test_linux_off_stops_the_timer_and_unlinks_both_units(ctl):
    rc, out, err = ctl.linux("off")
    assert rc == 0, err
    assert ctl.systemctl_calls() == [
        ["is-active", "--quiet", f"{UNIT}.timer"],
        ["stop", f"{UNIT}.timer"],
        ["disable", f"{UNIT}.service", f"{UNIT}.timer"]]
    assert "switched off" in out


def test_linux_off_when_inactive_says_so_and_exits_0(ctl):
    linux_off(ctl)
    rc, out, _ = ctl.linux("off")
    assert rc == 0 and "already off" in out
    assert [c[0] for c in ctl.systemctl_calls()] == ["is-active"]


def test_linux_off_reports_a_failed_stop(ctl):
    ctl.configure(systemctl={"stop": 5, "error": "Failed to stop: Access denied"})
    rc, out, err = ctl.linux("off")
    assert rc == 1 and "Access denied" in err and "switched off" not in out
    assert "disable" not in [c[0] for c in ctl.systemctl_calls()]


def test_linux_off_is_off_even_when_unlinking_fails(ctl):
    ctl.configure(systemctl={"disable": 1, "error": "Failed to disable unit"})
    rc, out, err = ctl.linux("off")
    assert rc == 0 and "switched off" in out and "Failed to disable unit" in err


def test_linux_status_says_whether_the_timer_is_active_and_never_warns_about_a_plist(ctl):
    ctl.old_plist.parent.mkdir(parents=True)
    ctl.old_plist.write_text("<plist/>")
    ctl.state_dir.mkdir(parents=True)
    (ctl.state_dir / "health.jsonl").write_text(log_line() + "\n")
    rc, out, err = ctl.linux("status")
    assert rc == 0, err
    assert out.splitlines()[0] == "The health watcher is on."
    assert "no alerts" in out and "Warning" not in out
    linux_off(ctl)
    assert ctl.linux("status")[1].splitlines()[0] == "The health watcher is off."
