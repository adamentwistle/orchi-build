# 8. Setup on Linux

Accepted, 2026-12-03.

## Context

ADR 6 made setup a Mac's only: on Linux nothing ran and the closing line said Orchi was not ready for it. Herdr's own
app and core installers already run on Linux, as does Claude Code's, and the Herdr app keeps its home in
`~/.config/herdr-app` there as on a Mac, so the content steps need no Linux form. What differs is how the system's own
programs are installed, how a job runs in the background and where a secret is kept. This ADR settles the first; the
background job and the secrets follow in their own changes.

## Decision

- **Linux runs the same steps as a Mac, less Apple's and Homebrew's.** The developer tools, Homebrew, terminal-notifier
  and the `brew install` steps for the GitHub CLI and Node are not in Linux's list. One step, "System packages", takes
  their place. Windows is still not ready, and nothing runs there.
- **The system's packages are checked, never installed.** Installing git, the GitHub CLI, Node with npm and
  notify-send takes sudo, and distributions differ in what they call each. So the step only looks: when something is
  missing it is broken, and its detail names what is missing and the one line that installs it all, for the first of
  pacman, apt-get and dnf on PATH (`sudo pacman -S --needed git github-cli nodejs npm libnotify`), else says to use the
  system's package manager. A node older than the version Orchi needs is named with its version, and its package is in
  the line. A GitHub command the settings name other than `gh` is looked for, as on a Mac, and never offered as a
  package. Tools a user keeps another way, such as through a version manager, count as there when they are on PATH.
- **The makers' own installers run as on a Mac**, after a yes: agent-browser through npm, Claude Code's script at
  claude.ai, and the Herdr app and core scripts at releases.herdr.dev, which install for Linux themselves.
- **usage-watch is left out on Linux for now.** It reads Claude Code's login from the macOS keychain and runs from
  launchd. Its Linux form is its own change. (ADR 9 gives it one.)
- **The platform is passed down.** `steps.steps(platform)` gives each platform's list, from `orchi.system.platform()`
  unless one is named, so tests ask for a Linux list without pretending to be one.

## Consequences

- A first run on a bare Linux computer stops at "System packages" until the user runs the line it gives, then carries
  on from there on the next run. The steps that need those packages say so meanwhile ("needs Node").
- The README still says Orchi needs a Mac. It changes when the mods, which start sessions with zsh and copy with
  pbcopy, run on Linux too.
