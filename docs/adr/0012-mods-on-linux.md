# 12. The mods on Linux

Accepted, 2026-12-04.

## Context

ADRs 8 to 10 made setup, the background jobs and the Linear key work on Linux, but the mods still assumed a Mac. A
session started from a panel ran `/bin/zsh -ic`, and so did the chat's headless `/usage` read, which fails on a
Linux computer with no zsh. Copying a command or a decision's line went through `pbcopy`, a pasted image in the chat
through `osascript`, and a link in a plan opened with `open`. The sidebar's jump to the agent that has waited longest
was `cmd-shift-u`, which off a Mac is Super+Shift+U, a chord the desktop keeps for itself. `scripts/herdr-dev` was a
zsh script that gave focus back through `lsappinfo` and `open -b`.

Herdr gives a mod `window().platform` ("macos", "linux" or "windows") but no clipboard, opener or environment, so
the mods run the system's own programs through `exec`. Herdr has no key that means Cmd on a Mac and Ctrl elsewhere.

## Decision

- **A session runs in the login shell when that is bash or zsh.** The panels hand `hc run` a fixed `/bin/sh` script
  that reads `$SHELL` where the terminal starts and `exec`s that shell with `-ic`, so its profile loads. The task,
  the profile folder and the message stay arguments, never shell text, and the shell starts again when Claude Code
  ends. Any other login shell, such as fish, can't run the script or take its arguments, so it gets zsh on a Mac,
  where it is the default, and bash elsewhere. The chat's headless read picks its shell the same way, and its
  watchdog script runs in bash or zsh. `bin/herdr-adapter` opens a tab in `$SHELL`, and with none, zsh on a Mac and
  bash elsewhere.
- **The platform comes from `window().platform`**, passed into the functions that need it, as the tickets panel's
  `openUrl` already did, so tests ask for each platform's commands without being on it.
- **The clipboard is wl-clipboard on Wayland and xclip on X11.** Copying pipes the text, still an argument, to
  `wl-copy` when `WAYLAND_DISPLAY` is set and it is installed, else to `xclip -selection clipboard` when `DISPLAY` is
  set. Both keep running to hold the clipboard, so their output goes to `/dev/null`, or `exec` would wait for them. A
  pasted image is the clipboard's `image/png` from `wl-paste` or `xclip`, written through a part file so a failed read
  leaves nothing. Other image types are not converted, as the Mac converts TIFF. When the tool is missing the panel
  says so and what to install: "Copying needs wl-copy: install wl-clipboard", or the same with xclip.
- **A plan's link opens with `xdg-open`**, `open` on a Mac and `explorer` on Windows, and still only an https link.
- **Orchi's keys files stay written for a Mac.** Off a Mac the Keys step turns a `cmd` modifier into `ctrl`, as
  Herdr's own Cmd keys are Ctrl+Shift keys there, so the jump is `ctrl-shift-u` on Linux. A test keeps every shipped
  `cmd` key a shift chord, so the change never takes a plain Ctrl letter that a program relies on.
- **`scripts/herdr-dev` is a bash script.** It finds `herdr-app` on `PATH` when `~/.local/bin` has none, and gives
  focus back only on a Mac. Its throwaway session uses the login shell as the panels do.

## Consequences

- On Linux the panels, the chat and the plan view need wl-clipboard (or xclip on X11) and xdg-open. Setup's System
  packages step doesn't check for them yet; until a press needs one, nothing says it is missing.
- A Linux computer that ran an earlier `orchi` keeps the `cmd-shift-u` it was given, which does nothing there, beside
  the new `ctrl-shift-u`.
- A fish user's sessions start in bash, with bash's profile. One who wants their own shell sets `SHELL` to zsh or
  bash for the app.
- On Wayland the chat's image paste reads PNG only. A program that copies only JPEG or BMP gives "No image on the
  clipboard".
