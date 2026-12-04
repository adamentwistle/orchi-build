import test from "node:test";
import assert from "node:assert/strict";
import { execFile, execFileSync } from "node:child_process";
import { chmodSync, existsSync, mkdirSync, mkdtempSync, readdirSync, readFileSync, symlinkSync, utimesSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { PRUNE_DAYS, clipboardImage, droppedImage, forgetImage, forgetImages, isImagePath, previewPath, pruneImages, splitDropped } from "../../mods/claude-chat/images.js";

const HOME = "/Users/me/.config/herdr-app";

function shell(reply = {}) {
  const calls = [];
  const exec = async (command, args) => {
    calls.push([command, ...args]);
    return reply[command] ?? { code: 0, stdout: "", stderr: "" };
  };
  return { exec, calls };
}

test("the clipboard's image lands in the app's folder, its path an argument and never script text", async () => {
  const { exec, calls } = shell({ osascript: { code: 0, stdout: "ok\n" } });
  assert.equal(await clipboardImage(exec, HOME, "1-a", { platform: "macos" }), `${HOME}/chat-images/1-a.png`);
  assert.deepEqual(calls[0], ["mkdir", "-p", "-m", "700", `${HOME}/chat-images`]);
  const [command, , , , script, path, board] = calls[1];
  assert.equal(command, "osascript");
  assert.equal(path, `${HOME}/chat-images/1-a.png`);
  assert.equal(board, "");
  assert.ok(!script.includes(HOME));
});

test("a clipboard with no image gives null", async () => {
  assert.equal(await clipboardImage(shell({ osascript: { code: 0, stdout: "none\n" } }).exec, HOME, "1", { platform: "macos" }), null);
  assert.equal(await clipboardImage(shell({ osascript: { code: 1, stdout: "" } }).exec, HOME, "1", { platform: "macos" }), null);
});

test("on a Mac a test can name a private pasteboard", async () => {
  const { exec, calls } = shell({ osascript: { code: 0, stdout: "ok" } });
  await clipboardImage(exec, HOME, "1", { platform: "macos", board: "herdr-chat-test" });
  assert.equal(calls[1].at(-1), "herdr-chat-test");
});

test("only the formats Claude Code takes count as images", () => {
  for (const path of ["/a/b.png", "/a/b.JPG", "/a/b.jpeg", "/a/b.gif", "/a/b.webp"]) assert.equal(isImagePath(path), true);
  for (const path of ["/a/b.txt", "/a/png", "/a/b.tiff", "", null, "/a\nb.png"]) assert.equal(isImagePath(path), false);
});

test("dropped files split into images and paths", () => {
  assert.deepEqual(splitDropped(["/a/b.png", "/a/c.txt", "/d.jpg"]), { images: ["/a/b.png", "/d.jpg"], others: ["/a/c.txt"] });
});

test("a dropped image is copied so it can be drawn", async () => {
  const { exec, calls } = shell();
  assert.equal(await droppedImage(exec, HOME, "/a/My Shot.PNG", "1-a"), `${HOME}/chat-images/1-a.png`);
  assert.deepEqual(calls[1], ["cp", "--", "/a/My Shot.PNG", `${HOME}/chat-images/1-a.png`]);
});

test("a dropped image that can't be copied goes by its own path", async () => {
  assert.equal(await droppedImage(shell({ cp: { code: 1 } }).exec, HOME, "/a/b.png", "1"), "/a/b.png");
});

test("a preview path is relative to the app's folder, and null outside it", () => {
  assert.equal(previewPath(HOME, `${HOME}/chat-images/1-a.png`), "chat-images/1-a.png");
  assert.equal(previewPath(HOME, "/a/b.png"), null);
  assert.equal(previewPath(HOME, `${HOME}/chat-images/../secret.png`), null);
});

test("a closing pane deletes the images it was holding, and only its own", async () => {
  const { exec, calls } = shell();
  await forgetImages(exec, HOME, [`${HOME}/chat-images/1-a.png`, "/Users/me/Desktop/shot.png", `${HOME}/chat-images/2-b.jpg`]);
  assert.deepEqual(calls, [["rm", "-f", `${HOME}/chat-images/1-a.png`], ["rm", "-f", `${HOME}/chat-images/2-b.jpg`]]);
});

test("a chat starting up deletes only old files with this mod's names, one folder deep", async () => {
  const { exec, calls } = shell();
  assert.equal(await pruneImages(exec, HOME), true);
  assert.deepEqual(calls, [["find", `${HOME}/chat-images`, "-maxdepth", "1", "-type", "f", "-name", "[0-9]*-*.*", "-mmin", `+${PRUNE_DAYS * 1440}`, "-delete"]]);
  assert.equal(await pruneImages(shell().exec, ""), false);
  assert.equal(await pruneImages(shell().exec, "relative/home"), false);
  assert.equal(await pruneImages(async () => { throw new Error("no find"); }, HOME), false);
});

// The real `find`, on a folder made for this test.
test("pruning keeps new files and other names, and deletes old ones of ours", async () => {
  const home = mkdtempSync(join(tmpdir(), "chat-prune-"));
  const dir = join(home, "chat-images");
  mkdirSync(join(dir, "nested"), { recursive: true });
  const old = Date.now() / 1000 - (PRUNE_DAYS + 1) * 86400;
  const files = { oldOurs: "1700000000000-abc123.png", newOurs: "1800000000000-def456.png", oldOther: "notes.txt", oldNested: "nested/1700000000000-x.png" };
  for (const name of Object.values(files)) writeFileSync(join(dir, name), "x");
  for (const key of ["oldOurs", "oldOther", "oldNested"]) utimesSync(join(dir, files[key]), old, old);
  const run = (command, args) => new Promise((resolve) => execFile(command, args, (error, stdout, stderr) => resolve({ code: error ? error.code ?? 1 : 0, stdout, stderr })));
  assert.equal(await pruneImages(run, home), true);
  assert.deepEqual(Object.fromEntries(Object.entries(files).map(([key, name]) => [key, existsSync(join(dir, name))])), { oldOurs: false, newOurs: true, oldOther: true, oldNested: true });
});

test("only this pane's own files are ever deleted", async () => {
  const { exec, calls } = shell();
  await forgetImage(exec, HOME, `${HOME}/chat-images/1-a.png`);
  await forgetImage(exec, HOME, "/Users/me/Desktop/shot.png");
  await forgetImage(exec, HOME, `${HOME}/chat-images/../settings.json`);
  assert.deepEqual(calls, [["rm", "-f", `${HOME}/chat-images/1-a.png`]]);
});

// ---- the clipboard's image on Linux, with the real sh and stand-in clipboard tools ----

// Only the stand-ins and the plain tools the script needs are on PATH, so the real clipboard is never read.
const which = (name) => execFileSync("/bin/sh", ["-c", `command -v ${name}`], { encoding: "utf8" }).trim();
function pasteWorld(tools) {
  const dir = mkdtempSync(join(tmpdir(), "paste-"));
  const bin = join(dir, "bin");
  mkdirSync(bin);
  for (const name of ["sh", "grep", "mv", "rm", "mkdir"]) symlinkSync(which(name), join(bin, name));
  for (const [name, body] of Object.entries(tools)) { writeFileSync(join(bin, name), `#!/bin/sh\n${body}\n`); chmodSync(join(bin, name), 0o755); }
  const exec = (display) => (command, args) => new Promise((resolve) => execFile(command, args, { env: { PATH: bin, ...display } },
    (error, stdout, stderr) => resolve({ code: error ? error.code ?? 1 : 0, stdout, stderr })));
  return { home: join(dir, "app"), exec };
}
const WAYLAND = { WAYLAND_DISPLAY: "wayland-test", DISPLAY: ":99" };
const WL_PNG = { "wl-paste": 'case "$1" in --list-types) printf "text/plain\\nimage/png\\n" ;; --type) printf PNGDATA ;; esac' };
const XCLIP_PNG = { xclip: 'case "$*" in *TARGETS*) printf "TARGETS\\nimage/png\\n" ;; *image/png*) printf XPNG ;; esac' };

test("on Wayland the clipboard's PNG comes from wl-paste, into the app's folder", { skip: process.platform === "win32" }, async () => {
  const w = pasteWorld(WL_PNG);
  const path = await clipboardImage(w.exec(WAYLAND), w.home, "1-a", { platform: "linux" });
  assert.equal(path, `${w.home}/chat-images/1-a.png`);
  assert.equal(readFileSync(path, "utf8"), "PNGDATA");
  assert.equal(existsSync(`${path}.part`), false);
});

test("on X11, or Wayland with no wl-paste, it comes from xclip's clipboard", { skip: process.platform === "win32" }, async () => {
  for (const display of [{ DISPLAY: ":99" }, WAYLAND]) {
    const w = pasteWorld(XCLIP_PNG);
    const path = await clipboardImage(w.exec(display), w.home, "1-a", { platform: "linux" });
    assert.equal(readFileSync(path, "utf8"), "XPNG");
  }
});

test("a clipboard with no PNG, or one that gives nothing, is no image and leaves no file", { skip: process.platform === "win32" }, async () => {
  const text = pasteWorld({ "wl-paste": 'case "$1" in --list-types) echo text/plain ;; *) echo hello ;; esac' });
  assert.equal(await clipboardImage(text.exec(WAYLAND), text.home, "1", { platform: "linux" }), null);
  const empty = pasteWorld({ "wl-paste": 'case "$1" in --list-types) echo image/png ;; *) exit 1 ;; esac' });
  assert.equal(await clipboardImage(empty.exec(WAYLAND), empty.home, "1", { platform: "linux" }), null);
  assert.deepEqual(readdirSync(`${empty.home}/chat-images`), []);
});

test("a missing clipboard tool is named, with what to install", { skip: process.platform === "win32" }, async () => {
  const w = pasteWorld({});
  await assert.rejects(clipboardImage(w.exec(WAYLAND), w.home, "1", { platform: "linux" }), /^Error: Pasting an image needs wl-paste: install wl-clipboard$/);
  await assert.rejects(clipboardImage(w.exec({ DISPLAY: ":99" }), w.home, "1", { platform: "linux" }), /^Error: Pasting an image needs xclip: install xclip$/);
  assert.equal(await clipboardImage(w.exec({}), w.home, "1", { platform: "linux" }), null);
});

test("off a Mac a test's private pasteboard reads nothing, so the real clipboard is never touched", async () => {
  const { exec, calls } = shell();
  assert.equal(await clipboardImage(exec, HOME, "1", { platform: "linux", board: "herdr-chat-test" }), null);
  assert.deepEqual(calls, []);
});

test("off a Mac the path is an argument, never script text", async () => {
  const { exec, calls } = shell({ sh: { code: 0, stdout: "ok\n" } });
  assert.equal(await clipboardImage(exec, HOME, "1-a", { platform: "linux" }), `${HOME}/chat-images/1-a.png`);
  const [command, flag, script, name, path] = calls[1];
  assert.deepEqual([command, flag, name, path], ["sh", "-c", "sh", `${HOME}/chat-images/1-a.png`]);
  assert.ok(!script.includes(HOME));
});
