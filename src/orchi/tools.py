"""The tools setup checks for and installs, each after the user agrees: the developer command-line tools, Homebrew,
the GitHub CLI, terminal-notifier, Node, agent-browser, Claude Code, and the Herdr app and core.

Each is installed the way its makers say to: Apple's own installer, Homebrew's script, `brew install`, `npm install -g`,
or the installer script from the maker's own address. Every program and download goes through orchi.system, and a
question is asked before anything is installed. An installer that fails is broken with the last line it printed.

On Linux the system's own packages (git, the GitHub CLI, Node, Python and notify-send) are only checked: installing them
takes sudo, which only the user should type, so a missing one is broken with the one line that installs them all.
"""
import os

from orchi import herdr, settings, system
from orchi import store as store_mod
from orchi.engine import SetupError, Step, broken, last_line, needs_fix, ok

HOMEBREW_URL = "https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh"
CLAUDE_URL = "https://claude.ai/install.sh"
HERDR_APP_URL = "https://releases.herdr.dev/app/install.sh"
HERDR_CORE_URL = "https://releases.herdr.dev/core/install.sh"
XCODE_SELECT = "/usr/bin/xcode-select"
INSTALL_WAIT = 30 * 60
POLL = 5
LONG = 30 * 60


def succeeded(done, what):
    if done.returncode == 124:
        raise SetupError(f"{what} took too long")
    if done.returncode != 0:
        raise SetupError(last_line(done.stdout) or f"{what} failed")


class Tool(Step):
    """A tool that is there or isn't, and is installed after a yes."""
    label = None

    def missing(self):
        """None when the tool is there, else why it isn't, in a few words."""
        raise NotImplementedError

    def needs(self):
        """Raises SetupError when something this tool needs is missing."""

    def install(self, ctx):
        raise NotImplementedError

    def check(self):
        why = self.missing()
        return ok() if why is None else needs_fix(why)

    def fix(self, ctx):
        self.needs()
        if ctx.ask(f"Install {self.label or self.name}?", ["Yes", "No"]) == "No":
            raise SetupError("not installed")
        self.install(ctx)
        return "installed"


class DeveloperTools(Tool):
    """Git and the developer command-line tools, from Apple's installer window."""
    name = "Developer tools"
    label = "the developer tools"

    def missing(self):
        return None if system.run([XCODE_SELECT, "-p"]).returncode == 0 else "not installed"

    def install(self, ctx):
        # It exits at once while the installer window opens; "already installed" exits non-zero and is fine too.
        ctx.run([XCODE_SELECT, "--install"])
        waited = 0
        while self.missing() and waited < INSTALL_WAIT:
            system.sleep(POLL)
            waited += POLL
        if self.missing():
            raise SetupError("finish the installer window, then run orchi again")


class Homebrew(Tool):
    name = "Homebrew"

    def missing(self):
        return None if system.find("brew") else "not installed"

    def install(self, ctx):
        # Its script asks for the password and a key press, so it runs with the terminal.
        succeeded(ctx.run(["/bin/bash", "-c", system.fetch(HOMEBREW_URL)], interactive=True, timeout=LONG), "Homebrew")
        found = system.find("brew")
        if found:
            system.add_to_path(os.path.dirname(found))


class Brewed(Tool):
    """A tool `brew install` puts in place."""
    formula = None
    binary = None

    def missing(self):
        return None if system.find(self.binary) else "not installed"

    def needs(self):
        if not system.find("brew"):
            raise SetupError("needs Homebrew")

    def install(self, ctx):
        brew = system.find("brew")
        succeeded(ctx.run([brew, "install", self.formula], timeout=LONG), self.formula)
        system.add_to_path(os.path.dirname(brew))


class GitHubCLI(Brewed):
    """The command github.command names, which is gh unless the settings say otherwise."""
    name = "GitHub CLI"
    label = "the GitHub CLI"
    formula = "gh"

    def command(self):
        return settings.read()["github"]["command"]

    def missing(self):
        command = self.command()
        found = os.path.isfile(command) and os.access(command, os.X_OK) if "/" in command else system.find(command)
        return None if found else (f"{command} is not on PATH" if command != self.formula else "not installed")

    def needs(self):
        command = self.command()
        if command != self.formula:
            raise SetupError(f"{command} is not on PATH")
        super().needs()


class TerminalNotifier(Brewed):
    name = "terminal-notifier"
    formula = binary = "terminal-notifier"


class Node(Brewed):
    name = "Node"
    formula = "node"

    def missing(self):
        node = system.find("node")
        if not node:
            return "not installed"
        major = herdr.node_major(node)
        if major is None:
            return f"could not read the version of node at {node}"
        return None if major >= herdr.NODE_MAJOR else f"node at {node} is version {major}"


class AgentBrowser(Tool):
    """agent-browser and the browser it drives. Its install has two stages, so a note in the state folder says the second
    one finished: the program being there is not enough."""
    name = "agent-browser"

    def marker(self):
        return store_mod.state_dir() / "agent-browser-browser"

    def missing(self):
        if not system.find("agent-browser"):
            return "not installed"
        return None if self.marker().is_file() else "browser not downloaded"

    def needs(self):
        if not system.find("agent-browser") and not system.find("npm"):
            raise SetupError("needs Node")

    def install(self, ctx):
        if not system.find("agent-browser"):
            npm = system.find("npm")
            succeeded(ctx.run([npm, "install", "-g", "agent-browser", *self.user_prefix(ctx, npm)], timeout=LONG), "npm")
        found = system.find("agent-browser")
        if not found:
            raise SetupError("npm did not put agent-browser on PATH")
        # Its own command downloads the browser it drives, and does nothing if it already has it.
        succeeded(ctx.run([found, "install"], timeout=LONG), "agent-browser install")
        ctx.folder(self.marker().parent)
        ctx.write(self.marker(), "")

    @staticmethod
    def user_prefix(ctx, npm):
        """On Linux, Node from the system's packages keeps global packages where only root can write, and setup never
        runs sudo, so agent-browser then goes under ~/.local, with its command in ~/.local/bin."""
        if system.platform() != "linux":
            return []
        done = ctx.run([npm, "prefix", "-g"], timeout=60)
        lines = done.stdout.strip().splitlines() if done.returncode == 0 else []
        prefix = lines[-1].strip() if lines else ""
        if prefix:
            modules = os.path.join(prefix, "lib", "node_modules")
            target = next((p for p in (modules, os.path.dirname(modules), prefix) if os.path.isdir(p)), None)
            if target and os.access(target, os.W_OK):
                return []
        return ["--prefix", os.path.expanduser("~/.local")]


class Official(Tool):
    """A tool installed by the script at its maker's address, run by the shell its maker names."""
    url = shell = None

    def install(self, ctx):
        succeeded(ctx.run([self.shell, "-s"], input=system.fetch(self.url), timeout=LONG), self.name)


class ClaudeCode(Official):
    name = "Claude Code"
    url, shell = CLAUDE_URL, "/bin/bash"

    def missing(self):
        return None if system.find("claude") else "not installed"


class HerdrApp(Official):
    name = "Herdr app"
    url, shell = HERDR_APP_URL, "/bin/sh"

    def missing(self):
        app = herdr.home() / "Applications" / "Herdr.app"
        return None if app.is_dir() or system.find("herdr-app") else "not installed"


class HerdrCore(Official):
    name = "Herdr core"
    url, shell = HERDR_CORE_URL, "/bin/sh"

    def missing(self):
        return None if system.find("hc") else "not installed"


# The package managers whose install line Orchi can give, in the order they are looked for, and what each calls the
# package that holds a program setup needs.
MANAGERS = (
    ("pacman", "sudo pacman -S --needed"),
    ("apt-get", "sudo apt-get install"),
    ("dnf", "sudo dnf install"),
)
PACKAGES = {
    "git": {"pacman": "git", "apt-get": "git", "dnf": "git"},
    "gh": {"pacman": "github-cli", "apt-get": "gh", "dnf": "gh"},
    "node": {"pacman": "nodejs", "apt-get": "nodejs", "dnf": "nodejs"},
    "npm": {"pacman": "npm", "apt-get": "npm", "dnf": "npm"},
    "python3": {"pacman": "python", "apt-get": "python3", "dnf": "python3"},
    "notify-send": {"pacman": "libnotify", "apt-get": "libnotify-bin", "dnf": "libnotify"},
    "secret-tool": {"pacman": "libsecret", "apt-get": "libsecret-tools", "dnf": "libsecret"},
}


def install_line(programs):
    """The command that installs the packages holding these programs, for the first package manager found, or None
    when there is none Orchi knows."""
    for manager, command in MANAGERS:
        if system.find(manager):
            names = list(dict.fromkeys(PACKAGES[p][manager] for p in programs))
            return f"{command} {' '.join(names)}"
    return None


def listed(words):
    return words[0] if len(words) == 1 else f"{', '.join(words[:-1])} and {words[-1]}"


class SystemPackages(Step):
    """On Linux: git, the GitHub CLI, Node with npm, Python for Orchi's scripts, and notify-send, from the system's
    packages. Checked only, since installing them takes sudo: what is missing is named with the one line that installs
    it."""
    name = "System packages"

    def check(self):
        absent, wanted, problems = [], [], []
        command = settings.read()["github"]["command"]
        for program in ("git", "gh", "node", "npm", "python3", "notify-send"):
            if program == "gh" and command != "gh":
                # A wrapper the settings name is the user's own, so no package is offered for it.
                if not (os.path.isfile(command) and os.access(command, os.X_OK) if "/" in command
                        else system.find(command)):
                    problems.append(f"{command} is not on PATH")
                continue
            found = system.find(program)
            if not found:
                absent.append(program)
                wanted.append(program)
            elif program == "node":
                major = herdr.node_major(found)
                if major is None:
                    problems.append(f"could not read the version of node at {found}")
                elif major < herdr.NODE_MAJOR:
                    problems.append(f"node at {found} is version {major}, and Orchi needs {herdr.NODE_MAJOR} or later")
                    wanted.append(program)
        if wanted:
            line = install_line(wanted)
            how = f"run {line}" if line else "install them with your system's package manager"
            problems.append(f"missing {listed(absent)}: {how}" if absent else how)
        return broken("; ".join(problems)) if problems else ok()


def steps(platform="darwin"):
    if platform == "linux":
        return [SystemPackages(), AgentBrowser(), ClaudeCode(), HerdrApp(), HerdrCore()]
    return [DeveloperTools(), Homebrew(), GitHubCLI(), TerminalNotifier(), Node(), AgentBrowser(), ClaudeCode(),
            HerdrApp(), HerdrCore()]
