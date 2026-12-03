# 11. orchi-hc, a name of its own for Orchi's Herdr command

Accepted, 2026-12-03.

## Context

Orchi's skills, commands and scripts reach the Herdr app through a wrapper that maps Herdr's agent, pane, tab and
worktree commands onto the app's `hc` (ADR 2). The wrapper was `bin/herdr`, the same name as the real Herdr
(Homebrew's `/opt/homebrew/bin/herdr` on a Mac, `/usr/bin/herdr` on Linux), which is the wrong Herdr in an app
terminal. So that `herdr` reached the wrapper, `orchi` wrote a launcher at `~/.local/libexec/orchi-app/herdr`, and the
panels, `agent start` and the health watcher's job put that folder first on the `PATH` of everything they started.

That hid the real `herdr` from every session Orchi started, and it still missed some calls. Claude Code typed by hand
in an app terminal had the real one, and so did a `zsh -c` command inside an agent, because `~/.zshenv` puts Homebrew
first in every zsh.

## Decision

- **The wrapper is `bin/orchi-hc`.** Every skill, command, script and doc calls `orchi-hc <group> <command>`, and
  nothing in Orchi runs a command named `herdr`. `bin/herdr-adapter` keeps its name, because nothing calls it but the
  wrapper. The `herdr` skill keeps its name, because it is about Herdr. The real Herdr's names stay as they are:
  `herdr-app`, the `herdr.space` and `herdr.tab` labels, `HERDR_ENV`, `herdr-browser` and `"herdr": "app"` in the lock.
- **The launcher is `~/.local/bin/orchi-hc`**, beside `hc`, `herdr-app` and `orchi`, which are on `PATH` already. The
  Launcher step writes it and records it as Orchi's, so `orchi uninstall` removes it.
- **Nothing changes `PATH` any more.** The panels and `agent start` give a session `HERDR_ENV=1`, and
  `CLAUDE_CONFIG_DIR` when the settings set `claude_dir`, and nothing else. The health watcher's job puts
  `~/.local/bin` first, for `orchi-hc`, `hc` and `herdr-app`.
- **The old launcher is retired through ownership.** The Launcher step treats `~/.local/libexec/orchi-app/herdr` as a
  file it no longer ships: `orchi doctor` names it, and the next `orchi` run removes it, then the folder once it is
  empty, but only while each is still the one Orchi wrote. A launcher someone changed, or a folder holding anything
  else, stays.
- **A private window keeps a launcher of its own.** `scripts/herdr-dev` writes `<home>/orchi-app/orchi-hc` for the
  checkout under test, and `agent start` there puts that folder first on the new session's `PATH`, through
  `ORCHI_APP_BIN`, so a test window never runs the installed Orchi.

## Consequences

- The real `herdr` and `orchi-hc` are both on `PATH` and neither hides the other, in every terminal. A session started
  by hand and a `zsh -c` command reach `orchi-hc` like any other.
- Allow rules written by hand for the old name, such as `Bash(herdr agent list:*)`, no longer match, and a session
  stalls on a permission prompt until each is changed to `orchi-hc`. They live in
  `<orchi_dir>/.claude/settings.local.json` and in project repos, which Orchi never writes, so the user changes them.
  `docs/setup.md` lists the new ones.
- A session that was running across the update still holds the old skills' `herdr` calls, and once the old launcher
  is gone they reach the real `herdr`. Start such sessions again after updating.
