"""The keychain, read through one function so every test can put a fake in its place: the macOS login keychain through
`security`, or on Linux the Secret Service (GNOME Keyring, KWallet and the like) through libsecret's `secret-tool`.

Orchi keeps the Linear API key as a generic password under the service LINEAR_SERVICE. find_password() is the only
code that starts either program to read. It never prints, logs or passes on what it reads.
"""
import os
import re
import subprocess

from orchi import system

SECURITY = "/usr/bin/security"
SECRET_TOOL = "secret-tool"
LINEAR_SERVICE = "orchi-linear"
ACCOUNT = "orchi"
LABEL = "Orchi: {}"
# What store_password will pass to `security -i`, whose own quoting is not Orchi's to guess at. Every Linear key is this.
SAFE = re.compile(r"[A-Za-z0-9._~+/=-]+")


def linux():
    return system.platform() == "linux"


def store_name():
    """What the user calls the store, for messages: the keychain on a Mac, the keyring on Linux."""
    return "keyring" if linux() else "keychain"


def find_password(service):
    """The password stored under `service`, or None when there is none, or no keychain on this computer."""
    if os.environ.get(system.SWITCH_OFF):
        return None
    argv = ([SECRET_TOOL, "lookup", "service", service] if linux() else
            [SECURITY, "find-generic-password", "-s", service, "-w"])
    try:
        done = subprocess.run(argv, capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=30)
    except (OSError, subprocess.TimeoutExpired):
        return None
    password = done.stdout.strip() if done.returncode == 0 else ""
    return password or None


def store_password(service, password):
    """Add a generic password to the login keychain, never over one that is there. The password goes down a pipe to
    `security -i`, or to `secret-tool store` on Linux, so it is on no command line any other process could read.
    `security -i` exits 0 even when its command failed, and on Linux an item already there is left as it is and
    counts as done, so a True only says it ran: read the password back with find_password to know it is kept."""
    if os.environ.get(system.SWITCH_OFF) or not (SAFE.fullmatch(service) and SAFE.fullmatch(password)):
        return False
    if linux():
        if find_password(service) is not None:
            return True  # secret-tool store would replace it, and that item is the user's
        argv, given = [SECRET_TOOL, "store", f"--label={LABEL.format(service)}", "service", service,
                       "account", ACCOUNT], password
    else:
        argv, given = [SECURITY, "-i"], f"add-generic-password -a {ACCOUNT} -s {service} -w {password}\n"
    try:
        done = subprocess.run(argv, input=given, capture_output=True, text=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return False
    return done.returncode == 0


def forget_command(service):
    """The shell command that deletes what store_password added, for an undo line."""
    if linux():
        return f"{SECRET_TOOL} clear service {service} account {ACCOUNT}"
    return f"security delete-generic-password -s {service}"
