"""The steps bare `orchi` and `orchi doctor` run, in order. Each is one thing Orchi checks and can fix."""
import os

from orchi import claude, herdr, migrate, paths, settings, sources, system, tools, usage
from orchi.engine import Step, broken, needs_fix, ok


class OrchiFiles(Step):
    """Orchi's own files (mods, themes, skills and the rest) are where the command expects them."""
    name = "Orchi files"

    def check(self):
        try:
            paths.data_dir()
        except FileNotFoundError:
            return broken("not found beside the orchi command")
        return ok()


class SettingsFolder(Step):
    """The folder settings.json lives in."""
    name = "Settings folder"

    def folder(self):
        return os.path.dirname(settings.path())

    def check(self):
        folder = self.folder()
        if os.path.isdir(folder):
            return ok()
        if os.path.lexists(folder):
            return broken(f"{folder} is not a folder")
        return needs_fix("missing")

    def fix(self, ctx):
        ctx.folder(self.folder())
        return "created"


class Settings(Step):
    """settings.json, when there is one, holds only values Orchi can use."""
    name = "Settings"

    def check(self):
        problems = settings.validate()
        return broken("; ".join(problems)) if problems else ok()


def core():
    """The steps every other step stands on."""
    return [OrchiFiles(), SettingsFolder(), Settings()]


def steps(platform=None):
    """Every step, in the order they run: the tools come first, since the Herdr steps need node and agent-browser, and
    the Herdr reload is last. The tracker comes before the Claude steps, because its folder needs its trust answered.
    The tools, usage-watch and the keys differ between a Mac and Linux; the platform is this computer's unless one is
    named."""
    platform = platform or system.platform()
    content = herdr.steps(platform)
    return [*core(), migrate.OldSettings(), *tools.steps(platform), sources.LegworkTracker(), *claude.steps(), *content,
            *sources.steps(), *usage.steps(platform), herdr.Reload(content)]
