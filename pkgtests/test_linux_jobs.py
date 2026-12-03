"""usage-watch on Linux: a systemd user timer in place of the launch agent, set up and taken away again. The fake Linux
(linux_help.py) stands in for systemd; nothing here starts the real systemctl."""
import io
import json
import os

import pytest

from engine_help import home  # noqa: F401
from linux_help import linux  # noqa: F401
from orchi import cli, engine, paths, screen, store, system, uninstall, usage


def go(fix=True):
    """Run the usage-watch step alone, the way a whole run would, and give the report."""
    out = io.StringIO()
    code = engine.run(usage.steps("linux"), fix=fix, screen=screen.Screen(out, as_json=True), store=store.Store())
    return code, json.loads(out.getvalue())


def detail(report):
    return report["steps"][0]["detail"]


def units(home):
    here = home / ".config" / "systemd" / "user"
    return here / usage.SERVICE, here / usage.TIMER, here / "timers.target.wants" / usage.TIMER


@pytest.fixture
def ready(linux):
    linux.everything()
    linux.usage, linux.loaded = None, False
    return linux


def test_it_reads_once_in_the_foreground_then_writes_the_timer_and_starts_it(ready, home):
    code, report = go()
    assert code == 0, report
    now = next(i for i, c in enumerate(ready.calls) if "--now" in c)
    assert ready.calls[now + 1:now + 3] == [("systemctl", "--user", "daemon-reload"),
                                            ("systemctl", "--user", "restart", usage.TIMER)]
    service, timer, link = units(home)
    assert os.readlink(link) == str(timer)
    owned = {r["path"] for r in store.Store().owned()}
    assert {str(service), str(timer), str(link)} <= owned
    assert ready.loaded and go(fix=False)[0] == 0


def test_the_service_runs_this_install_of_usage_watch_and_logs_to_the_cache_folder(ready, home):
    go()
    service, timer, _ = units(home)
    text = service.read_text()
    assert f'ExecStart="/usr/bin/python3" "{paths.data_dir()}/bin/usage-watch"\n' in text
    assert f"StandardError=append:{home}/.cache/orchi/usage-watch.log\n" in text
    assert f'Environment="ORCHI_SETTINGS={os.environ["ORCHI_SETTINGS"]}"\n' in text
    assert "@" not in text and "#" not in text and not text.startswith("\n")
    assert "OnUnitActiveSec=5min" in timer.read_text() and "WantedBy=timers.target" in timer.read_text()


def test_without_orchi_settings_set_the_service_has_no_environment_line(ready, home, monkeypatch):
    monkeypatch.delenv("ORCHI_SETTINGS")
    go()
    assert "Environment" not in units(home)[0].read_text()


def test_a_path_with_a_percent_or_a_quote_is_written_so_systemd_reads_it_back_as_it_is(ready, home, monkeypatch):
    odd = home / 'my "orchi" 100%'
    monkeypatch.setattr(paths, "data_dir", lambda real=paths.data_dir: odd if odd.exists() else real())
    real = paths.data_dir()
    (odd / "systemd").mkdir(parents=True)
    for name in (usage.SERVICE, usage.TIMER):
        (odd / "systemd" / f"{name}.template").write_text((real / "systemd" / f"{name}.template").read_text())
    go()
    assert f'ExecStart="/usr/bin/python3" "{home}/my \\"orchi\\" 100%%/bin/usage-watch"' in units(home)[0].read_text()


def test_xdg_config_home_is_where_systemd_looks_when_it_is_set(ready, home, monkeypatch):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(home / "conf"))
    go()
    assert (home / "conf" / "systemd" / "user" / usage.TIMER).is_file()
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative/conf")
    assert usage.unit_dir() == home / ".config" / "systemd" / "user"


def test_no_login_leaves_the_timer_off_and_says_to_sign_in(ready, home):
    ready.login = "no-login"
    code, report = go()
    assert code == 1 and "sign in to Claude Code" in detail(report)
    assert not ready.program("systemctl") and not units(home)[1].exists()


def test_a_status_that_clears_up_by_itself_starts_the_timer_anyway(ready):
    ready.login = "offline"
    go()
    assert ready.program("systemctl", "--user", "restart")


def test_a_changed_timer_file_is_written_again_and_the_timer_restarted(ready, home):
    go()
    timer = units(home)[1]
    timer.write_text(timer.read_text().replace("5min", "1h"))
    code, report = go(fix=False)
    assert code == 1 and detail(report) == "timer files out of date"
    ready.calls.clear()
    assert go()[0] == 0 and "5min" in timer.read_text()
    assert ready.program("systemctl", "--user", "restart")


def test_a_timer_that_stopped_is_started_again(ready, home):
    go()
    ready.loaded = False
    code, report = go(fix=False)
    assert code == 1 and detail(report) == "timer not running"
    assert go()[0] == 0 and ready.loaded


def test_systemctl_failing_is_a_broken_step_with_its_own_words(ready):
    real = ready.systemctl
    ready.systemctl = lambda argv: (system.Result(1, "Failed to connect to bus: No medium found")
                                    if argv[2] == "daemon-reload" else real(argv))
    code, report = go()
    assert code == 1 and detail(report) == "Failed to connect to bus: No medium found" and not ready.loaded


def test_a_private_window_leaves_the_real_timer_alone(linux, home, monkeypatch):
    monkeypatch.setenv("HERDR_APP_HOME", str(home / ".config" / "hd" / "x"))
    code, report = go()
    assert code == 0 and linux.calls == []


# Uninstall

@pytest.fixture
def started(ready, home):
    assert go()[0] == 0
    ready.calls.clear()
    return ready


def test_uninstall_stops_the_timer_before_its_files_go_and_names_it(started, home, capsys):
    assert cli.main(["uninstall", "--yes"]) == 0
    out = capsys.readouterr().out
    assert started.program("systemctl") == [("systemctl", "--user", "stop", usage.TIMER, usage.SERVICE)]
    assert not started.loaded and not any(os.path.lexists(p) for p in units(home))
    assert "the usage-watch timer" in out.splitlines()[0]


def test_uninstall_goes_on_when_the_timer_was_already_stopped(started, home, capsys):
    started.loaded = False
    assert cli.main(["uninstall", "--yes"]) == 0
    assert not any(os.path.lexists(p) for p in units(home))


def test_a_timer_that_will_not_stop_keeps_its_file_and_is_a_problem(started, home, capsys):
    started.systemctl = lambda argv: system.Result(1, "Failed to connect to bus: No medium found")
    assert cli.main(["uninstall", "--yes"]) == 1
    out = capsys.readouterr().out
    assert units(home)[1].exists() and started.loaded
    assert "could not unload the timer: Failed to connect to bus: No medium found" in out


def test_the_link_that_starts_the_timer_at_login_is_not_taken_for_the_timer(home):
    _, timer, link = units(home)
    assert uninstall.is_agent(timer) and not uninstall.is_agent(link)
    assert uninstall.is_agent(home / "Library" / "LaunchAgents" / "orchi.usage-watch.plist")
