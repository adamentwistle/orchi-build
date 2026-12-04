import test from "node:test";
import assert from "node:assert/strict";
import { opener } from "../../mods/plan-view/opener.js";

test("a plan's link opens with the system's opener on each platform", () => {
  const url = "https://github.com/o/r/pull/7";
  assert.deepEqual(opener("macos", url), ["open", ["--", url]]);
  assert.deepEqual(opener("linux", url), ["xdg-open", [url]]);
  assert.deepEqual(opener("windows", url), ["explorer", [url]]);
  assert.deepEqual(opener(undefined, url), ["xdg-open", [url]]);
});

test("only an https link opens", () => {
  for (const url of ["http://x.test", "file:///etc/passwd", "-x", "javascript:alert(1)", "", null, undefined]) {
    for (const platform of ["macos", "linux", "windows"]) assert.equal(opener(platform, url), null);
  }
});
