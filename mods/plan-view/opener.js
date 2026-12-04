// The system's opener for a link in a plan, as the tickets panel's open.js picks it. Only an https link opens.
// No Herdr imports, so `node --test` can load this file. `platform` is `window().platform`.
export function opener(platform, url) {
  if (!/^https:\/\//.test(String(url ?? ""))) return null;
  if (platform === "macos") return ["open", ["--", url]];
  if (platform === "windows") return ["explorer", [url]];
  return ["xdg-open", [url]];
}
