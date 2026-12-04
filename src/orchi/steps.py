"""The steps bare `orchi` and `orchi doctor` run, in order. Each is one thing Orchi checks and can fix."""
import os

from orchi import claude, herdr, migrate, paths, settings, settings_write, sources, system, tools, usage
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


class OrchiFolder(Step):
    """orchi_dir holds Orchi's scripts, since the switchboard starts in it and runs them from its bin/. A checkout the
    settings name, or one at ~/orchi-build, stays. Without one, as after an install, it is the files that came with
    this command, and a new install moves it along when a new Python puts them somewhere else."""
    name = "Orchi folder"

    @staticmethod
    def has_scripts(folder):
        return bool(folder) and os.path.isfile(os.path.join(folder, "bin", "switchboard-lock"))

    def written(self):
        folder = paths.data_dir()
        try:
            return "~/" + str(folder.relative_to(herdr.home()))
        except ValueError:
            return str(folder)

    def check(self):
        if self.has_scripts(settings.read()["orchi_dir"]):
            return ok()
        return needs_fix(f"set to {self.written()}")

    def fix(self, ctx):
        value = self.written()
        settings_write.change(ctx, lambda s: s.__setitem__("orchi_dir", value))
        return f"set to {value}"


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
    return [*core(), migrate.OldSettings(), OrchiFolder(), *tools.steps(platform), sources.LegworkTracker(), *claude.steps(), *content,
            *sources.steps(), *usage.steps(platform), herdr.Reload(content)]
