# 9. usage-watch on Linux

Accepted, 2026-12-03.

## Context

ADR 8 left usage-watch out on Linux. It read Claude Code's login from the macOS keychain with `security`, and ran from a
launch agent. Without it, Herd, the Orchi panel, the chat pane, usage-guard and switchboard-wait have no usage numbers
on Linux. Claude Code on Linux keeps the login in the profile's `.credentials.json`, mode 600, holding the same JSON as
the keychain entry. systemd runs a user's background jobs.

## Decision

- **The login comes from the profile's `.credentials.json`**, the one file Claude Code itself writes there: `claude_dir`
  from the settings, else `~/.claude`. There are no other places to look and no fallbacks. A file with no usable login
  is `no-login`, as on a Mac. The statuses stay the same, so every reader and doctor work unchanged.
- **The job is a systemd user timer**, `orchi-usage-watch.timer` and `.service` in `~/.config/systemd/user`. It runs once
  when it starts and 5 minutes after each run, matching the launch agent's `RunAtLoad` and `StartInterval`.
- **Setup makes the timer's `timers.target.wants` link itself** instead of running `systemctl enable`. Then all three
  paths are in Orchi's ownership records and `orchi uninstall` takes them away like any other file. It also never
  leaves a link that systemctl made and Orchi doesn't know about.
- **Uninstall stops the timer before its file goes**, the way it unloads the launch agent first on a Mac. Which one it
  does depends on the recorded file (plist or timer), not on the platform it runs on. A timer that is not loaded counts
  as stopped.
- **Python is a system package Orchi checks for on Linux.** The job runs `/usr/bin/python3`, as on a Mac, and the
  `uv` that installs Orchi can bring its own Python, so a computer may have none of its own.

## Consequences

- A Linux user who signs in to Claude Code with `CLAUDE_CONFIG_DIR` pointing somewhere other than `claude_dir` gets
  `no-login`, the same limit the keychain lookup has on a Mac.
- A machine whose user manager isn't running, such as an SSH login without lingering, fails at
  `systemctl --user daemon-reload` and setup shows systemctl's own words.
