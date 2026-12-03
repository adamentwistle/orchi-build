"""The Linear key on Linux: kept in the Secret Service through secret-tool, which setup asks for before it asks for the
key. The real secret-tool is never started: subprocess.run is replaced where the keychain module calls it, and the
setup tests use the fake Linux's keychain (linux_help.py)."""
import io
import json

import pytest

from conftest import REAL
from engine_help import home  # noqa: F401
from linux_help import linux  # noqa: F401
from orchi import engine, migrate, screen, settings, sources, store, system
from orchi.tickets import keychain

KEY = "made-up-linear-key-0001"


class Done:
    def __init__(self, code=0, out=""):
        self.returncode, self.stdout, self.stderr = code, out, ""


@pytest.fixture
def secret_tool(monkeypatch):
    """What secret-tool was asked, and a place to put what it holds."""
    monkeypatch.delenv("ORCHI_NO_SYSTEM")
    monkeypatch.setattr(system, "platform", lambda: "linux")
    monkeypatch.setattr(keychain, "find_password", REAL["keychain.find_password"])
    held, calls = {}, []

    def run(argv, **kw):
        calls.append((argv, kw))
        if argv[1] == "lookup":
            value = held.get(argv[3])
            return Done(0, value) if value else Done(1)
        if argv[1] == "store":
            held[argv[argv.index("service") + 1]] = kw["input"]
            return Done(0)
        raise AssertionError(argv)

    monkeypatch.setattr(keychain.subprocess, "run", run)
    return held, calls


def test_on_linux_the_key_is_looked_up_by_its_service(secret_tool):
    held, calls = secret_tool
    held["orchi-linear"] = KEY
    assert keychain.find_password("orchi-linear") == KEY
    assert calls[0][0] == ["secret-tool", "lookup", "service", "orchi-linear"]


def test_on_linux_the_key_goes_to_secret_tool_down_a_pipe_and_in_no_argument(secret_tool):
    held, calls = secret_tool
    assert keychain.store_password("orchi-linear", KEY) is True
    argv, kw = calls[-1]
    assert argv == ["secret-tool", "store", "--label=Orchi: orchi-linear", "service", "orchi-linear", "account", "orchi"]
    assert kw["input"] == KEY and KEY not in " ".join(argv)
    assert keychain.find_password("orchi-linear") == KEY


def test_on_linux_a_key_already_there_is_left_as_it_is(secret_tool):
    held, calls = secret_tool
    held["orchi-linear"] = "the-users-own"
    assert keychain.store_password("orchi-linear", KEY) is True
    assert [c[0][1] for c in calls] == ["lookup"] and held["orchi-linear"] == "the-users-own"


def test_on_linux_a_missing_secret_tool_finds_nothing_and_keeps_nothing(monkeypatch):
    monkeypatch.delenv("ORCHI_NO_SYSTEM")
    monkeypatch.setattr(system, "platform", lambda: "linux")

    monkeypatch.setattr(keychain, "find_password", REAL["keychain.find_password"])

    def missing(argv, **kw):
        raise FileNotFoundError(2, "No such file or directory", argv[0])
    monkeypatch.setattr(keychain.subprocess, "run", missing)
    assert keychain.find_password("orchi-linear") is None
    assert keychain.store_password("orchi-linear", KEY) is False


def test_the_undo_line_deletes_with_the_platforms_own_tool(monkeypatch):
    monkeypatch.setattr(system, "platform", lambda: "linux")
    assert keychain.forget_command("orchi-linear") == "secret-tool clear service orchi-linear account orchi"
    monkeypatch.setattr(system, "platform", lambda: "darwin")
    assert keychain.forget_command("orchi-linear") == "security delete-generic-password -s orchi-linear"


def test_messages_call_the_store_a_keyring_on_linux_and_a_keychain_on_a_mac(monkeypatch):
    monkeypatch.setattr(system, "platform", lambda: "linux")
    assert keychain.store_name() == "keyring"
    monkeypatch.setattr(system, "platform", lambda: "darwin")
    assert keychain.store_name() == "keychain"


# Setup

def go(step):
    out = io.StringIO()
    code = engine.run([step], fix=True, screen=screen.Screen(out, as_json=True), store=store.Store())
    return code, json.loads(out.getvalue())["steps"][0]


def test_without_secret_tool_the_linear_step_names_its_package_before_asking_for_the_key(linux, home):
    linux.packages()
    linux.settings(sources=["linear"])
    code, step = go(sources.Linear())
    assert code == 1 and step["status"] == "broken"
    assert step["detail"] == "keeping the Linear key needs secret-tool: run sudo pacman -S --needed libsecret"
    assert linux.asked == [] and linux.keychain == {}


def test_with_secret_tool_the_linear_key_is_asked_for_and_kept(linux, home):
    linux.packages()
    linux.executable(linux.bin / "secret-tool")
    linux.settings(sources=["linear"])
    code, step = go(sources.Linear())
    assert code == 0, step
    assert "Linear API key" in linux.asked and linux.keychain == {"orchi-linear": linux.secret}


def test_moving_the_key_out_of_linear_json_on_linux_needs_secret_tool_first_and_leaves_the_file(linux, home):
    linux.packages(manager="apt-get")
    old = home / ".config" / "herdr-app" / "linear.json"
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_text(json.dumps({"apiKey": KEY}))
    code, step = go(migrate.LinearKey())
    assert code == 1 and "needs secret-tool: run sudo apt-get install libsecret-tools" in step["detail"]
    assert linux.asked == [] and json.loads(old.read_text()) == {"apiKey": KEY}


def test_moving_the_key_on_linux_gives_an_undo_line_with_secret_tool(linux, home, capsys):
    linux.packages()
    linux.executable(linux.bin / "secret-tool")
    old = home / ".config" / "herdr-app" / "linear.json"
    old.parent.mkdir(parents=True, exist_ok=True)
    old.write_text(json.dumps({"apiKey": KEY}))
    out = io.StringIO()
    code = engine.run([migrate.LinearKey()], fix=True, screen=screen.Screen(out, as_json=False), store=store.Store())
    assert code == 0, out.getvalue()
    assert linux.keychain == {"orchi-linear": KEY} and "apiKey" not in json.loads(old.read_text())
    assert "secret-tool clear service orchi-linear account orchi" in out.getvalue()
    assert linux.asked == ["Move your Linear API key from linear.json into the keyring?"]
    assert "moved to the keyring" in out.getvalue() and "keychain" not in out.getvalue()
