"""The usage-watch step: its first read of Claude Code's login while the user is at the screen, then its launch agent,
or on Linux its systemd user timer.

docs/usage-watch.md ("Setup's first read") is the spec. The first read runs in the foreground, so macOS can ask whether
`security` may read the entry. `ok` loads the launch agent; no login or a refused keychain leaves it off and says so;
any other status clears up by itself, so the agent is loaded anyway. A private window leaves the real launch agent alone.
Linux has no keychain to ask: the first read only finds whether there is a login, and the timer follows the same rules.
"""
import os
import re
from pathlib import Path
from xml.sax.saxutils import escape

from orchi import herdr, paths, system
from orchi.engine import Step, broken, needs_fix, ok
from orchi.tools import XCODE_SELECT, SetupError, last_line

LABEL = "orchi.usage-watch"
PYTHON = "/usr/bin/python3"
LAUNCHCTL = "/bin/launchctl"
SYSTEMCTL = "systemctl"
SERVICE = "orchi-usage-watch.service"
TIMER = "orchi-usage-watch.timer"
FIRST_READ = 130
UNLOAD_TRIES = 10
STATUSES = ("ok", "no-login", "keychain-denied", "keychain-locked", "login-expired", "rate-limited", "offline",
            "endpoint-changed")


class UsageWatch(Step):
    """usage-watch has read the login once and its launch agent is loaded."""
    name = "usage-watch"

    def script(self):
        return str(paths.data_dir() / "bin" / "usage-watch")

    def plist(self):
        return herdr.home() / "Library" / "LaunchAgents" / f"{LABEL}.plist"

    def domain(self):
        return f"gui/{os.getuid()}"

    def report(self):
        done = system.run([PYTHON, self.script(), "--status", "--json"], timeout=60)
        return system.json_object(done.stdout)

    def rendered(self):
        text = (paths.data_dir() / "launchd" / "orchi.usage-watch.plist.template").read_text()
        text = re.sub(r"<!--.*?-->\s*", "", text, flags=re.S)
        settings_path = os.environ.get("ORCHI_SETTINGS")
        block = ("\t<key>EnvironmentVariables</key>\n\t<dict>\n\t\t<key>ORCHI_SETTINGS</key>\n"
                 f"\t\t<string>{escape(os.path.abspath(os.path.expanduser(settings_path)))}</string>\n\t</dict>\n"
                 if settings_path else "")
        text = "".join(block if line.strip() == "@ORCHI_SETTINGS@" else line for line in text.splitlines(keepends=True))
        return text.replace("@ORCHI@", escape(str(paths.data_dir()))).replace("@HOME@", escape(str(herdr.home())))

    def check(self):
        if herdr.private_window():
            return ok()
        # Without the developer tools /usr/bin/python3 is only a stub that opens Apple's installer.
        if system.run([XCODE_SELECT, "-p"]).returncode != 0:
            return broken("needs the developer tools")
        found = self.report()
        if found is None:
            return broken("usage-watch gave no report")
        why = found.get("broken")
        if why == "cache folder not private":
            return broken(why)
        if why:
            return needs_fix(why)
        try:
            same = self.plist().read_text() == self.rendered()
        except OSError:
            same = False
        return ok() if same else needs_fix("launch agent file out of date")

    def loaded(self):
        return system.run([LAUNCHCTL, "print", f"{self.domain()}/{LABEL}"], timeout=30).returncode == 0

    def first_read(self, ctx):
        """Run usage-watch --now and give its status, or raise when it leaves the job off."""
        # The first read happens here, in the foreground, so the user can click Allow.
        first = ctx.run([PYTHON, self.script(), "--now"], timeout=FIRST_READ)
        # The status is the last line that is one, since a warning printed after it is merged into the same output.
        lines = [line.strip() for line in first.stdout.splitlines()]
        status = next((line for line in reversed(lines) if line in STATUSES), last_line(first.stdout))
        if status not in STATUSES:
            raise SetupError(status or "usage-watch's first read did not finish")
        if status == "no-login":
            raise SetupError("no Claude Code login: sign in to Claude Code, then run orchi again")
        if status == "keychain-denied":
            raise SetupError("the keychain refused usage-watch: allow it, then run orchi again")
        return status

    def fix(self, ctx):
        self.first_read(ctx)
        plist = self.plist()
        ctx.folder(plist.parent)
        ctx.write(plist, self.rendered())
        if self.loaded():
            ctx.run([LAUNCHCTL, "bootout", f"{self.domain()}/{LABEL}"], timeout=30)
            # Bootout returns before the agent is gone, and loading it again meanwhile fails with an I/O error.
            for _ in range(UNLOAD_TRIES):
                if not self.loaded():
                    break
                system.sleep(1)
        done = ctx.run([LAUNCHCTL, "bootstrap", self.domain(), str(plist)], timeout=30)
        if done.returncode != 0:
            raise SetupError(last_line(done.stdout) or "launchctl could not load the launch agent")
        return "loaded"


class LinuxUsageWatch(UsageWatch):
    """Linux: usage-watch has read the login once and its systemd user timer runs. The service and timer files go in
    ~/.config/systemd/user, and setup links the timer into timers.target.wants itself, in place of `systemctl enable`,
    so all three are Orchi's on record and uninstall takes them away like any other file."""

    def units(self):
        return unit_dir()

    def files(self):
        """Each file the timer needs, with what it should hold: the service, the timer, and the link that starts the
        timer at login (a Path target)."""
        here = self.units()
        return [(here / SERVICE, self.unit(SERVICE)), (here / TIMER, self.unit(TIMER)),
                (here / "timers.target.wants" / TIMER, here / TIMER)]

    def unit(self, name):
        """systemd/<name>.template with its comment lines dropped and its placeholders filled in."""
        lines = []
        for line in (paths.data_dir() / "systemd" / f"{name}.template").read_text().splitlines(keepends=True):
            if line.startswith("#"):
                continue
            if line.strip() == "@ORCHI_SETTINGS@":
                settings_path = os.environ.get("ORCHI_SETTINGS")
                if settings_path:
                    full = os.path.abspath(os.path.expanduser(settings_path))
                    lines.append(f'Environment="ORCHI_SETTINGS={_quoted(full)}"\n')
                continue
            lines.append(line.replace('"@ORCHI@', '"' + _quoted(str(paths.data_dir())))
                         .replace("@HOME@", _unquoted(str(herdr.home()))))
        return "".join(lines).lstrip("\n")

    def same(self):
        for path, want in self.files():
            try:
                if isinstance(want, Path):
                    if not path.is_symlink() or os.readlink(path) != os.fspath(want):
                        return False
                elif path.read_text() != want:
                    return False
            except OSError:
                return False
        return True

    def check(self):
        if herdr.private_window():
            return ok()
        found = self.report()
        if found is None:
            return broken("usage-watch gave no report")
        why = found.get("broken")
        if why == "cache folder not private":
            return broken(why)
        if why:
            return needs_fix(why)
        return ok() if self.same() else needs_fix("timer files out of date")

    def fix(self, ctx):
        self.first_read(ctx)
        for path, want in self.files():
            ctx.folder(path.parent)
            if isinstance(want, Path):
                ctx.link(want, path)
            else:
                ctx.write(path, want)
        # daemon-reload picks up the new files, and restart starts the timer, or starts it again with a changed one.
        for args in (["daemon-reload"], ["restart", TIMER]):
            done = ctx.run([SYSTEMCTL, "--user", *args], timeout=30)
            if done.returncode != 0:
                raise SetupError(last_line(done.stdout) or f"systemctl --user {args[0]} failed")
        return "started"


def unit_dir():
    """Where systemd looks for a user's own units: $XDG_CONFIG_HOME/systemd/user, else ~/.config/systemd/user."""
    config = os.environ.get("XDG_CONFIG_HOME")
    base = Path(config) if config and os.path.isabs(config) else herdr.home() / ".config"
    return base / "systemd" / "user"


def _unquoted(value):
    """A value for a unit file line, where % starts a specifier."""
    return value.replace("%", "%%")


def _quoted(value):
    """A value for inside double quotes in a unit file line."""
    return _unquoted(value).replace("\\", "\\\\").replace('"', '\\"')


def steps(platform="darwin"):
    return [LinuxUsageWatch() if platform == "linux" else UsageWatch()]
