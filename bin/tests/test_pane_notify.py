"""Tests for bin/pane-notify.

orchi-hc is a stub beside the hook that records every call, answers `pane current` with the pane each test sets the way
bin/herdr-adapter does (a pane's label is its `name`, its title is `terminal_title`), and exits with codes each
test sets. terminal-notifier and afplay are stubs on PATH that record their calls in the same file, so a banner is
a ["terminal-notifier", ...] call; terminal-notifier's stdin is recorded after "STDIN". afplay is there to prove
it is never run: the Herdr app plays its own sounds. HOME is a temporary directory. The hook input is the JSON
Claude Code sends on stdin.
"""
import time
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parent / "pane-notify"

HERDR = """#!{python}
import json, sys
args = sys.argv[1:]
with open({calls!r}, "a") as f:
    f.write(json.dumps(args) + "\\n")
cfg = json.load(open({cfg!r}))
if args[:2] == ["pane", "current"]:
    if cfg.get("get_rc"):
        print(json.dumps({{"error": {{"code": "pane_not_found"}}}}), file=sys.stderr)
        sys.exit(cfg["get_rc"])
    given = cfg.get("pane", {{}})
    pane = {{"pane_id": args[args.index("--pane") + 1], "cwd": given.get("cwd"),
             "terminal_title": given.get("title", ""), "title": given.get("label") or given.get("title", "")}}
    if given.get("label"):
        pane["name"] = given["label"]
    print(json.dumps({{"id": "cli:pane:current", "result": {{"pane": pane, "type": "pane_current"}}}}))
    sys.exit(0)
sys.exit(cfg.get("show_rc", 0))
"""

RECORDER = """#!{python}
import json, sys
call = [{name!r}] + sys.argv[1:]
if {name!r} == "terminal-notifier":
    call += ["STDIN", sys.stdin.read()]
with open({calls!r}, "a") as f:
    f.write(json.dumps(call) + "\\n")
cfg = json.load(open({cfg!r}))
sys.exit(cfg.get({rc!r}, 0))
"""


class Env:
    def __init__(self, tmp_path):
        self.bin = tmp_path / "bin"
        self.bin.mkdir()
        self.calls_file = tmp_path / "calls.jsonl"
        self.cfg_file = tmp_path / "cfg.json"
        self.configure(pane={"cwd": "/Users/me/Projects/orchi"})
        stub = self.bin / "orchi-hc"
        stub.write_text(HERDR.format(python=sys.executable, calls=str(self.calls_file),
                                     cfg=str(self.cfg_file)))
        stub.chmod(0o755)
        for name, rc in (("terminal-notifier", "notify_rc"), ("afplay", "play_rc")):
            rec = self.bin / name
            rec.write_text(RECORDER.format(python=sys.executable, calls=str(self.calls_file),
                                           cfg=str(self.cfg_file), name=name, rc=rc))
            rec.chmod(0o755)
        self.home = tmp_path / "home"
        self.home.mkdir()
        # The hook runs from a copy beside the orchi-hc stub, as the real one runs beside bin/orchi-hc.
        self.script = self.bin / "pane-notify"
        shutil.copy(SCRIPT, self.script)
        # The real herdr, and an orchi-hc from somewhere else, first on PATH. Neither may be asked.
        self.wrong = tmp_path / "wrong"
        self.wrong.mkdir()
        self.wrong_calls = tmp_path / "wrong-calls"
        for name in ("herdr", "orchi-hc"):
            (self.wrong / name).write_text(f"#!/bin/sh\necho asked >> {self.wrong_calls}\nexit 1\n")
            (self.wrong / name).chmod(0o755)

    def configure(self, **cfg):
        self.cfg_file.write_text(json.dumps(cfg))

    def pane(self, **pane):
        pane.setdefault("cwd", "/Users/me/Projects/orchi")
        self.configure(pane=pane)

    def run(self, hook_input, herdr=True, **env_extra):
        env = {k: v for k, v in os.environ.items()
               if not k.startswith(("HC_", "HERDR_", "CLAUDE_CODE_ENTRYPOINT"))}
        env["PATH"] = f"{self.wrong}:{self.bin}:{env['PATH']}"
        env["HOME"] = str(self.home)
        if herdr:
            env.update(HC_TERMINAL_ID="t7")
        env["CLAUDE_CODE_ENTRYPOINT"] = "cli"
        env.update(env_extra)
        env = {k: v for k, v in env.items() if v is not None}
        return subprocess.run([sys.executable, str(self.script)], input=json.dumps(hook_input),
                              capture_output=True, text=True, env=env, timeout=30)

    def calls(self):
        if not self.calls_file.exists():
            return []
        return [json.loads(line) for line in self.calls_file.read_text().splitlines()]

    def shows(self):
        """Banners: the terminal-notifier calls, with no herdr notification show."""
        assert not [c for c in self.calls() if c[:2] == ["notification", "show"]]
        return [c for c in self.calls() if c[0] == "terminal-notifier"]

    def sounds_played(self):
        # afplay would be started detached, so give it a moment to record itself.
        time.sleep(0.3)
        return [c for c in self.calls() if c[0] == "afplay"]


def stop(**extra):
    return dict({"session_id": "s1", "hook_event_name": "Stop",
                 "cwd": "/Users/me/Projects/orchi", "stop_hook_active": False}, **extra)


def notification(kind="permission_prompt", message="Claude needs your permission to use Bash"):
    return {"session_id": "s1", "hook_event_name": "Notification",
            "cwd": "/Users/me/Projects/orchi", "message": message,
            "notification_type": kind}


def opt(call, name):
    return call[call.index(name) + 1] if name in call else None


@pytest.fixture
def env(tmp_path):
    return Env(tmp_path)


# Who notifies

def test_orchestrator_pane_by_title_notifies_done(env):
    env.pane(title="orch-birch")
    done = env.run(stop())
    assert done.returncode == 0
    [show] = env.shows()
    assert opt(show, "-title") == "orch-birch: done"
    assert ["pane", "current", "--pane", "t7"] in env.calls()


def test_orchestrator_pane_by_label_notifies(env):
    env.pane(label="orch-cedar", title="Tidy the settings page")
    env.run(stop())
    [show] = env.shows()
    assert opt(show, "-title") == "orch-cedar: done"


def test_normal_session_notifies_under_its_title(env):
    env.pane(title="Overnight run")
    env.run(stop())
    [show] = env.shows()
    assert opt(show, "-title") == "Overnight run: done"


def test_normal_session_without_title_uses_directory_name(env):
    env.pane(cwd="/Users/me/Projects/cedar")
    env.run(stop())
    [show] = env.shows()
    assert opt(show, "-title") == "cedar: done"


@pytest.mark.parametrize("pane", [
    {"label": "switchboard", "title": "switchboard"},
    {"label": "switchboard"},
    {"title": "switchboard"},
])
def test_switchboard_pane_is_quiet(env, pane):
    env.pane(**pane)
    done = env.run(stop())
    assert done.returncode == 0
    assert env.shows() == []


@pytest.mark.parametrize("pane", [
    {"label": "fw-wait-script", "title": "Rewrite the wait script"},
    {"label": "fw-x"},
])
def test_fanout_worker_pane_is_quiet(env, pane):
    env.pane(**pane)
    env.run(stop())
    env.run(notification())
    assert env.shows() == []


def test_label_beats_title(env):
    # A worker whose session got renamed still counts as a worker.
    env.pane(label="fw-x", title="orch-birch")
    env.run(stop())
    assert env.shows() == []


def test_subagent_is_quiet_and_asks_herdr_nothing(env):
    env.pane(title="orch-birch")
    env.run(stop(agent_id="a1", agent_type="general-purpose"))
    env.run(notification() | {"agent_id": "a1"})
    assert env.calls() == []


def test_subagent_stop_is_quiet(env):
    env.pane(title="orch-birch")
    env.run({"session_id": "s1", "hook_event_name": "SubagentStop"})
    assert env.calls() == []


@pytest.mark.parametrize("entrypoint", ["sdk-cli", "sdk-py", "sdk-ts"])
def test_headless_claude_is_quiet(env, entrypoint):
    # claude -p run from a script inside an orchestrator's pane inherits its pane id.
    env.pane(title="orch-birch")
    env.run(stop(), CLAUDE_CODE_ENTRYPOINT=entrypoint)
    assert env.calls() == []


def test_outside_herdr_does_nothing(env):
    done = env.run(stop(), herdr=False)
    assert done.returncode == 0
    assert env.calls() == []


def test_it_asks_the_wrapper_beside_it_never_one_on_path(env):
    # The hook belongs to the Orchi whose bin it is in, whatever PATH the session has.
    env.pane(title="orch-birch")
    env.run(stop())
    assert not env.wrong_calls.exists()
    assert len(env.shows()) == 1


def test_a_terminal_herdr_pane_id_alone_does_nothing(env):
    # Terminal Herdr is not supported: only an app terminal, which has HC_TERMINAL_ID, notifies.
    env.pane(title="orch-birch")
    done = env.run(stop(), herdr=False, HERDR_ENV="1", HERDR_PANE_ID="wAX:p2")
    assert done.returncode == 0
    assert env.calls() == []


# What it says

def test_permission_prompt_asks_with_request_sound(env):
    env.pane(title="orch-birch")
    env.run(notification())
    [show] = env.shows()
    assert opt(show, "-title") == "orch-birch: needs you"
    assert opt(show, "STDIN") == "Claude needs your permission to use Bash"


def test_elicitation_dialog_asks(env):
    env.pane(title="orch-birch")
    env.run(notification("elicitation_dialog", "Claude has a question"))
    [show] = env.shows()
    assert opt(show, "-title") == "orch-birch: needs you"


@pytest.mark.parametrize("kind", ["idle_prompt", "auth_success", ""])
def test_other_notifications_are_quiet(env, kind):
    # idle_prompt repeats a done.
    env.pane(title="orch-birch")
    env.run(notification(kind, "Claude is waiting for your input"))
    assert env.shows() == []


def test_done_body_is_first_line_of_last_message(env):
    env.pane(title="orch-birch")
    env.run(stop(last_assistant_message="PR 29 is open with the hook.\n\nDetails follow."))
    [show] = env.shows()
    assert opt(show, "STDIN") == "PR 29 is open with the hook."


def test_long_body_is_cut(env):
    env.pane(title="orch-birch")
    env.run(stop(last_assistant_message="x" * 500))
    [show] = env.shows()
    body = opt(show, "STDIN")
    assert len(body) <= 120
    assert body.endswith("...")


def test_done_without_message_says_claude_finished(env):
    env.pane(title="orch-birch")
    env.run(stop())
    [show] = env.shows()
    assert opt(show, "STDIN") == "Claude finished"


def test_title_is_cut(env):
    env.pane(title="t" * 300)
    env.run(stop())
    [show] = env.shows()
    assert len(opt(show, "-title")) <= 80


# Never in the way

def test_unknown_pane_is_quiet(env):
    # Can't tell a worker from an orchestrator: say nothing.
    env.configure(get_rc=1)
    done = env.run(stop())
    assert done.returncode == 0
    assert env.shows() == []


def test_failed_show_still_exits_zero_and_prints_nothing(env):
    env.configure(pane={"title": "orch-birch", "cwd": "/x"}, show_rc=1)
    done = env.run(stop())
    assert done.returncode == 0
    assert done.stdout == ""


def test_bad_input_exits_zero(env):
    env.pane(title="orch-birch")
    done = subprocess.run([sys.executable, str(SCRIPT)], input="not json",
                          capture_output=True, text=True, timeout=30,
                          env=dict(os.environ, PATH=f"{env.bin}:{os.environ['PATH']}", HC_TERMINAL_ID="t7"))
    assert done.returncode == 0
    assert env.shows() == []


def test_missing_herdr_exits_zero(env):
    (env.bin / "orchi-hc").unlink()
    done = env.run(stop(), PATH=str(env.bin))
    assert done.returncode == 0


def test_it_plays_no_sound_because_the_app_plays_its_own(env):
    env.pane(title="orch-birch")
    env.run(stop())
    env.run(notification())
    [done, asks] = env.shows()
    assert "-sound" not in done and "-sound" not in asks
    assert env.sounds_played() == []


def test_failed_banner_still_exits_zero(env):
    env.configure(pane={"title": "orch-birch", "cwd": "/x"}, notify_rc=1)
    done = env.run(stop())
    assert done.returncode == 0
    assert done.stdout == ""


def test_missing_terminal_notifier_exits_zero(env):
    (env.bin / "terminal-notifier").unlink()
    env.pane(title="orch-birch")
    done = env.run(stop(), PATH=str(env.bin))
    assert done.returncode == 0
    assert done.stdout == ""


@pytest.mark.parametrize("first", ["- PR 30 is open.", "[x] done", "(see below)", '"quoted"'])
def test_body_goes_on_stdin_so_a_leading_dash_or_bracket_survives(env, first):
    # terminal-notifier refuses a -message value starting with -, [, (, { or a quote.
    env.pane(title="orch-birch")
    env.run(stop(last_assistant_message=first + "\nmore"))
    [show] = env.shows()
    assert "-message" not in show
    assert opt(show, "STDIN") == first


# No path of its own, and a banner even where terminal-notifier is not installed.

def test_the_script_names_no_install_folder():
    text = SCRIPT.read_text()
    assert "/opt/" not in text
    assert "/usr/local" not in text
    assert "PANE_NOTIFY_NOTIFIER" not in text


def osascript_only(env):
    (env.bin / "terminal-notifier").unlink()
    stub = env.bin / "osascript"
    stub.write_text(RECORDER.format(python=sys.executable, calls=str(env.calls_file), cfg=str(env.cfg_file),
                                    name="osascript", rc="osa_rc"))
    stub.chmod(0o755)
    return f"{env.wrong}:{env.bin}:/usr/bin:/bin"


def banners(env):
    return [c for c in env.calls() if c[0] == "osascript"]


def test_without_terminal_notifier_the_banner_goes_through_osascript(env):
    path = osascript_only(env)
    env.pane(title="orch-birch")
    done = env.run(stop(last_assistant_message="PR 30 is open.\nmore"), PATH=path)
    assert done.returncode == 0
    [shown] = banners(env)
    # Title and body are arguments the script reads, never text spliced into it.
    assert shown[shown.index("--"):] == ["--", "orch-birch: done", "PR 30 is open."]
    assert "orch-birch" not in " ".join(shown[1:shown.index("--")])
    assert env.shows() == []


@pytest.mark.parametrize("first", ['say "hi" & quit', "- a bullet", "\\ backslash", "-e extra"])
def test_osascript_gets_awkward_text_as_arguments(env, first):
    path = osascript_only(env)
    env.pane(title="orch-birch")
    env.run(stop(last_assistant_message=first), PATH=path)
    [shown] = banners(env)
    assert shown[-1] == first
    assert first not in " ".join(shown[1:shown.index("--")])


def test_osascript_is_not_used_when_terminal_notifier_is_there(env):
    stub = env.bin / "osascript"
    stub.write_text(RECORDER.format(python=sys.executable, calls=str(env.calls_file), cfg=str(env.cfg_file),
                                    name="osascript", rc="osa_rc"))
    stub.chmod(0o755)
    env.pane(title="orch-birch")
    env.run(stop())
    assert len(env.shows()) == 1
    assert banners(env) == []


def test_a_failing_osascript_still_exits_zero(env):
    path = osascript_only(env)
    env.configure(pane={"title": "orch-birch", "cwd": "/x"}, osa_rc=1)
    done = env.run(stop(), PATH=path)
    assert done.returncode == 0
    assert done.stdout == ""


def test_a_worker_pane_is_quiet_on_every_banner_route(env):
    for route in (osascript_only, notify_send_only):
        path = route(env)
        env.pane(label="fw-b7-bundled", title="Make the bundled pieces")
        env.run(stop(), PATH=path)
        assert banners(env) == [] and linux_banners(env) == [] and env.shows() == []


# Linux: no terminal-notifier and no osascript, so notify-send shows it. PATH holds only the stubs, so the real
# notify-send on a Linux test machine is never reached.

def notify_send_only(env):
    (env.bin / "terminal-notifier").unlink(missing_ok=True)
    (env.bin / "osascript").unlink(missing_ok=True)
    stub = env.bin / "notify-send"
    stub.write_text(RECORDER.format(python=sys.executable, calls=str(env.calls_file), cfg=str(env.cfg_file),
                                    name="notify-send", rc="ns_rc"))
    stub.chmod(0o755)
    return f"{env.wrong}:{env.bin}"


def linux_banners(env):
    return [c for c in env.calls() if c[0] == "notify-send"]


def test_on_linux_the_banner_goes_through_notify_send(env):
    path = notify_send_only(env)
    env.pane(title="orch-birch")
    done = env.run(stop(last_assistant_message="PR 30 is open.\nmore"), PATH=path)
    assert done.returncode == 0 and done.stdout == ""
    assert linux_banners(env) == [["notify-send", "-a", "Orchi", "--", "orch-birch: done", "PR 30 is open."]]
    assert env.shows() == [] and banners(env) == []


@pytest.mark.parametrize("first", ["- a bullet", "-e extra", '"quoted"'])
def test_notify_send_gets_a_leading_dash_after_the_options_end(env, first):
    path = notify_send_only(env)
    env.pane(title="orch-birch")
    env.run(stop(last_assistant_message=first), PATH=path)
    [shown] = linux_banners(env)
    assert shown[shown.index("--") + 1:] == ["orch-birch: done", first]


def test_on_linux_a_permission_prompt_says_it_needs_you(env):
    path = notify_send_only(env)
    env.pane(title="orch-birch")
    env.run(notification(), PATH=path)
    [shown] = linux_banners(env)
    assert shown[shown.index("--") + 1] == "orch-birch: needs you"


def test_a_failing_notify_send_still_exits_zero(env):
    path = notify_send_only(env)
    env.configure(pane={"title": "orch-birch", "cwd": "/x"}, ns_rc=1)
    done = env.run(stop(), PATH=path)
    assert done.returncode == 0 and done.stdout == ""
