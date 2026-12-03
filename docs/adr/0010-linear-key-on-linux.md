# 10. The Linear key on Linux

Accepted, 2026-12-03.

## Context

Orchi keeps the Linear API key as a generic password in the macOS login keychain, under the service `orchi-linear`, and
only `orchi.tickets.keychain` reads or writes it, through `/usr/bin/security`. Linux has no `security`. Its desktops
keep secrets in the Secret Service (GNOME Keyring, KWallet and others), which libsecret's `secret-tool` reads and writes
from a shell.

## Decision

- **On Linux the key goes in the Secret Service through `secret-tool`**, under the attributes `service orchi-linear`
  and `account orchi`, and is looked up by `service`. That is the same name it has in the macOS keychain, and the same
  module is still the only code that touches it. Every caller works unchanged.
- **The key goes to `secret-tool store` down a pipe**, never on a command line, as it goes to `security -i` on a Mac.
- **An item that is already there is left alone.** `secret-tool store` would replace it, unlike
  `security add-generic-password`, so `store_password` looks first and leaves an item it finds, which is the user's.
  Callers already read the key back and compare, so they see the same thing as on a Mac.
- **secret-tool is asked for only when the key is.** Most Linux setups never use Linear, so it isn't among the system
  packages every run checks. The Linear step, and the move out of `linear.json`, check for it before they ask anything,
  and name the package that holds it with the same install line as the system packages (`libsecret`, or
  `libsecret-tools` on apt).
- **The undo line uses the platform's own tool**: `secret-tool clear service orchi-linear account orchi` on Linux.
- **Messages say "keyring" on Linux** and "keychain" on a Mac, from `keychain.store_name()`, since those are the
  words each desktop uses for its store. The module and its service name stay `keychain` and `orchi-linear`.

## Consequences

- A Linux session with no Secret Service running, such as a bare SSH login, finds no key and can't keep one. The Linear
  step then says the keyring did not keep the key, and `LINEAR_API_KEY` still works there as on a Mac.
- A locked keyring may show the desktop's own unlock prompt the first time Orchi reads the key in a session.
