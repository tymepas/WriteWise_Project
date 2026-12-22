// Guards the colour tokens in theme.css: the pairs the interface actually uses must keep
// WCAG AA contrast in both themes. Semi-transparent tokens are composited over --surface.
import fs from "fs";
import path from "path";

const css = fs.readFileSync(path.join(__dirname, "theme.css"), "utf8");

function tokens(selector) {
  const start = css.indexOf(`${selector} {`);
  const body = css.slice(start, css.indexOf("\n}", start));
  const out = {};
  for (const [, name, value] of body.matchAll(/--([\w-]+):\s*([^;]+);/g)) out[name] = value.trim();
  return out;
}

const light = tokens(":root");
const palettes = { light, dark: { ...light, ...tokens(':root[data-theme="dark"]') } };

function parse(value) {
  const hex = value.match(/^#([0-9a-f]{6})$/i);
  if (hex) return [0, 2, 4].map((i) => parseInt(hex[1].slice(i, i + 2), 16)).concat(1);
  const rgba = value.match(/^rgba\(\s*([\d.]+),\s*([\d.]+),\s*([\d.]+),\s*([\d.]+)\s*\)$/);
  if (rgba) return rgba.slice(1).map(Number);
  throw new Error(`Unsupported colour: ${value}`);
}

function over(fg, bg) {
  const a = fg[3];
  return [0, 1, 2].map((i) => fg[i] * a + bg[i] * (1 - a)).concat(1);
}

function luminance([r, g, b]) {
  const lin = (c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  };
  return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b);
}

function contrast(palette, fgName, bgName) {
  const surface = parse(palette.surface);
  const bg = over(parse(palette[bgName]), surface);
  const fg = over(parse(palette[fgName]), bg);
  const [hi, lo] = [luminance(fg), luminance(bg)].sort((x, y) => y - x);
  return (hi + 0.05) / (lo + 0.05);
}

const TEXT = ["text", "text-2", "text-muted", "text-subtle", "placeholder", "accent-text"];
const SURFACES = ["bg", "bg-2", "surface", "surface-2", "surface-sunken"];
const PAIRS = [
  ...TEXT.flatMap((fg) => SURFACES.map((bg) => [fg, bg, 4.5])),
  ["on-primary", "primary", 4.5],
  ["warn", "warn-bg", 4.5],
  // Body text inside a warning panel (Conversation Studio warnings, Writing Studio integrity findings).
  ["text-2", "warn-bg", 4.5],
  ["danger", "danger-bg", 4.5],
  ["success", "success-bg", 4.5],
  ["info", "info-bg", 4.5],
  // Non-text contrast (WCAG 1.4.11): focus ring and control outlines.
  ["focus", "surface", 3],
  ["focus", "bg", 3],
  ["border-strong", "surface", 3],
];

describe.each(Object.keys(palettes))("%s theme", (name) => {
  test.each(PAIRS)("--%s on --%s is at least %s:1", (fg, bg, minimum) => {
    expect(contrast(palettes[name], fg, bg)).toBeGreaterThanOrEqual(minimum);
  });
});
