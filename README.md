# Orchi

Orchi customises the [Herdr](https://github.com/ogulcancelik/herdr) desktop app for running many Claude Code agents at
once. It adds its own look and panels for tickets, agents, and progress. It also adds an orchestration layer that plans
work, hands it to agents, and answers for you when they need a decision.

## Install

Orchi runs on a Mac or on Linux. Run this command in a terminal:

```bash
curl -fsSL https://raw.githubusercontent.com/adamentwistle/orchi-build/main/install.sh | sh
```

The installer installs `uv` if you do not have it, installs Orchi, and then runs `orchi` to set everything up. The
`orchi` setup command asks before installing anything and ends with Herdr showing Orchi. Run `orchi` again whenever your
setup drifts out of sync, or run `orchi doctor` to check it without changing anything.

![orchi typed in a plain Herdr, its questions answered, and the window turning into Orchi](docs/demo/setup.gif)

## What you need

Orchi needs a Mac or a Linux desktop, a Claude account, and [legwork](https://github.com/adamentwistle/legwork). Setup
installs the rest after you agree: Herdr, Claude Code, the GitHub CLI, Node, and the smaller tools.

**On Linux**, Orchi never runs `sudo`. Setup checks for `git`, the GitHub CLI, Node with `npm`, Python, and
`notify-send`. If any are missing, setup prints a single command to install them with your package manager (`pacman`,
`apt-get`, or `dnf`). Run that command, then run `orchi` again. Orchi's background jobs are systemd user timers, so
Linux needs a systemd user session. Copying from the panels and pasting images into the chat need `wl-clipboard` on
Wayland or `xclip` on X11. Setup doesn't check for these yet.

**Legwork is required.** Legwork is the project tracker Orchi works from: one Markdown file per project, each with a
next prompt and a log. Planning reads from legwork. In each run, an orchestrator and its worker agents work on one
legwork project, and the run ends with legwork's `/wrap`. A ticket from any source needs a legwork project before Go (in
the Tickets panel) can plan it.

Setup installs legwork's plugin and uses the tracker at `$LEGWORK_DIR`, or `~/legwork` if `$LEGWORK_DIR` is not set. If
no tracker exists there, setup creates one. To keep the tracker somewhere else, set `LEGWORK_DIR` before running
`orchi`.

**Other ticket sources are optional.** Legwork is always on. Setup asks about each additional source, and you can link
any of them:

| Source | What you link | What it needs |
| --- | --- | --- |
| Legwork | Your projects | Always on |
| GitHub | Issues from the repos you name | `gh` signed in |
| Linear | The teams and projects you pick | A Linear API key, kept in the keychain on a Mac or the keyring on Linux |
| Markdown | Task files, or folders of them | Their paths |

To change your ticket sources later, edit `~/.config/orchi/settings.json` (see [Settings](#settings)). Run
`orchi doctor` to see what is missing.

## Update

```bash
orchi update
```

`orchi update` moves to the latest release, prints the old and new versions, and runs setup again so everything stays up
to date. If you already have the latest release, it says so and stops.

## Uninstall

```bash
orchi uninstall
```

`orchi uninstall` asks once for confirmation, then removes the files, links, folders, and background jobs that Orchi
created. Pass `--yes` to skip the prompt. It leaves in place any file you changed after Orchi wrote it, and lists those
files at the end.

It also keeps the backups in `~/.local/state/orchi/backups`, your settings file if you changed it, the Linear API key in
the keychain or keyring, and the programs that setup installed.

Then remove the `orchi` command itself:

```bash
uv tool uninstall orchi
```

## The window

### Spaces, agents and panels

The sidebar lists each space with its agents grouped by status, and puts any agent that needs you at the top. The header
above each terminal shows what it is and when it needs you. Buttons in the tab bar open Tickets, Orchi, and Herd. A
toggle beside them switches a session between its terminal and chat views. In an orchestrator's tab, one more button
opens its progress pane.

### Tickets

The Tickets panel lists open tickets from every chosen source in one place. Open a ticket to read it, select the ones
you want, check the session's choices, and start the planner with Go.

![The Tickets panel: one Markdown ticket opened and read, two ticked, the review set to Haiku, and Go starting a planner and its switchboard](docs/demo/tickets.gif)

### Orchi and a run

The Orchi panel holds decisions, plans, and running orchestrators. Beside an orchestrator, the progress pane shows its
run task by task, and the plan pane shows a project's roadmap.

![An orchestrator with three workers: its one decision answered in the Orchi panel, the orchestrator passing the answer on, and the progress pane moving from 2 of 5 to 3 of 5](docs/demo/orchi-run.gif)

### Herd

The Herd panel shows everything the current session has started on one map, with a row for each worker.

![The Herd panel on a running orchestrator, its three workers on the map and in rows, at full width and back](docs/demo/herd.gif)

### Chat

The chat pane shows a Claude Code session as a thread and sends what you type to it.

![A session swapped to the chat pane, a message typed and sent, the reply arriving with its tool calls, and back to the terminal](docs/demo/chat.gif)

## Settings

Orchi reads `~/.config/orchi/settings.json` (`$ORCHI_SETTINGS` for the scripts). Every key is optional and falls back to
its default when left out. The schema is in `src/orchi/settings.schema.json`. Never put secrets in this file.

| Key | What it is | Default |
| --- | --- | --- |
| `claude_dir` | Claude Code profile folder used by sessions that Orchi starts | Claude Code's own, `~/.claude` |
| `orchi_dir` | Folder holding Orchi's scripts in `bin/`: a checkout, or the files installed with `orchi` | `~/orchi-build` if it is a checkout, else setup sets the installed files |
| `legwork_dir` | Path to the legwork tracker | Set by setup: `$LEGWORK_DIR`, or `~/legwork` |
| `worker_limit` | Workers that can run at once across all runs (1 to 50) | `6` |
| `usage_guard_percent` | How full a usage limit can get, as a percentage from 1 to 100, before usage-guard pauses a session | `95` |
| `sources` | Ticket sources planning reads: `legwork`, `github`, `linear`, `markdown` | `["legwork"]` |
| `github.own_owners` | GitHub users and organisations that are yours | none |
| `github.repos` | GitHub repos whose issues appear as tickets, as `owner/repo` | none |
| `github.command` | Command that runs `gh`, such as `gh-personal` | `gh` |
| `linear.teams` | Linear teams to pull in, by team key | none (issues assigned to you) |
| `linear.projects` | Linear projects to pull in, by id | none |
| `linear.repos` | Folder each Linear team works in, by team key | none |
| `linear.legwork_projects` | Legwork project each Linear project belongs to, by Linear project id | none |
| `markdown.paths` | Markdown task files, or folders of them | none |

Legwork is always a source.

The Linear API key is never a setting. Orchi uses `LINEAR_API_KEY` when set, and otherwise reads the key stored under
the service `orchi-linear`. On a Mac, that is a generic password in the login keychain. On Linux, it is an item in the
keyring (GNOME Keyring, KWallet, or another Secret Service), kept with `secret-tool`. When you add Linear, setup asks
you to install `secret-tool` (from `libsecret`) if it is missing.

Until setup moves them, these values still count for any keys left out of `settings.json`: `workerLimit` in
`~/.config/herdr-app/orchi.json`, and `teams`, `repos`, `legwork.dir`, and `legwork.projects` in
`~/.config/herdr-app/linear.json`.

## What's here

| Path | What it is |
| --- | --- |
| `themes/`, `scripts/build-themes.py` | Orchi's dark and light themes, and the script that builds them from its palette |
| `config/` | Herdr settings for the themes, and the browser's entry in the `+` menu |
| `mods/` | The panels (chat, Herd, progress, Tickets, Orchi, plan view) and the sidebar list and chrome |
| `layouts/`, `keys/` | The layout that holds the panels, and their keys |
| `sounds/` | Alert sounds and their sources |
| `browser/` | The browser pane that agents drive |
| `bin/` | Orchestration scripts: the switchboard, `orchi-hc` (Orchi's command for the Herdr app), and hooks |
| `skills/`, `commands/` | Claude Code skills and commands for planning and orchestration |
| `launchd/`, `systemd/` | Background jobs (usage-watch and the switchboard's health watcher) for a Mac (`launchd/`) and Linux (`systemd/`) |
| `docs/` | Setup and how each piece works |
| `tests/`, `bin/tests/` | Tests |

## Commands

![orchi doctor checking every step, orchi update finding it already has the newest, and orchi uninstall removing what it made](docs/demo/orchi.gif)

```bash
uv tool install .             # install the `orchi` command from this checkout
orchi                         # put the themes, mods, layout, keys, sounds, and browser pane into Herdr
orchi doctor                  # check the setup without changing anything
orchi update                  # move to the latest release, then run setup
orchi uninstall               # remove what Orchi created
orchi tickets                 # list open tickets from every chosen source; add --json for agents
orchi tickets show ENG-12     # show one ticket by its reference
orchi tickets states ENG-12   # list the states a Linear ticket can move to, in board order
orchi tickets move ENG-12 Done --comment "Merged"   # write a change: asks first (or --yes); --dry-run to preview
orchi tickets sync legwork:birch --dry-run          # preview what /wrap's Linear sync would change
scripts/herdr-dev             # run a private Herdr for testing
node --test tests/            # run the panel tests
python3 -m pytest bin/tests pkgtests   # run the script and package tests
```

![orchi tickets listing every source's open tickets, then one legwork ticket and one Markdown ticket shown](docs/demo/tickets-command.gif)

See `docs/setup.md` for details on the switchboard, and `docs/legwork-sync.md` for the line that hands legwork's Linear
sync to `orchi tickets sync`.

## Licence

MIT. See `LICENSE`. Parts come from other projects; see `NOTICE.md`.
