// Stream Mode's settings (docs/stream_mode.md): their defaults, and loading and saving
// them in this browser, for the Stream Mode window (stream.js), which shows them, and the
// settings window (stream_settings.js), which changes them.

// The settings, kept in this browser under SETTINGS_KEY. The defaults are the window as
// first built; sizes are percentages of it, the labels' text and the line in pixels.
export const SETTINGS_KEY = "golf-stream-settings";
export const SECTIONS = ["header", "hole", "total"];
export const DEFAULTS = Object.freeze({
  headerText: 100,
  totalText: 100,
  labelText: 16,
  line: 6,
  // the buttons at the map's top right (hole, green, clear, zoom) and bottom right (help,
  // settings), each as a percentage of their first size
  topButtons: 100,
  bottomButtons: 100,
  order: SECTIONS,
  // the header and total boxes; the hole's number and the total in the map's top-left
  // and bottom-left corners; and the two sets of buttons
  show: {
    header: true,
    total: true,
    mapHole: false,
    mapTotal: false,
    topButtons: true,
    bottomButtons: true,
  },
  colors: {
    border: "#fcfcfc",
    text: "#fcfcfc",
    muted: "#bcbcbc",
    accent: "#f8b800",
    route: "#fcfcfc",
    preview: "#f8b800",
    background: "#000000",
  },
  // the Stream Mode window's size, inside its frame, as it was last left; the window
  // opens at it
  window: { width: 600, height: 1000 },
});
// how big or small a window size is taken from storage
const WINDOW_RANGE = [200, 8000];
// each number setting's range, as its slider in stream_settings.html gives it
export const RANGES = {
  headerText: [50, 200],
  totalText: [50, 200],
  labelText: [8, 40],
  line: [2, 20],
  topButtons: [50, 200],
  bottomButtons: [50, 200],
};
// which number settings show as a percentage, the rest being pixels
export const PERCENTAGES = new Set([
  "headerText",
  "totalText",
  "topButtons",
  "bottomButtons",
]);

// The saved settings, each kept only if it is one the window could have saved, over
// the defaults; nothing saved, or a browser that keeps nothing, gives the defaults.
export function loadSettings() {
  const settings = structuredClone(DEFAULTS);
  let saved;
  try {
    saved = JSON.parse(window.localStorage.getItem(SETTINGS_KEY) ?? "{}");
  } catch {
    return settings;
  }
  if (typeof saved !== "object" || saved === null) return settings;
  for (const [name, [low, high]] of Object.entries(RANGES)) {
    const value = saved[name];
    if (Number.isFinite(value) && value >= low && value <= high) settings[name] = value;
  }
  if (
    Array.isArray(saved.order) &&
    saved.order.length === SECTIONS.length &&
    SECTIONS.every((section) => saved.order.includes(section))
  )
    settings.order = [...saved.order];
  for (const section of Object.keys(DEFAULTS.show))
    if (typeof saved.show?.[section] === "boolean")
      settings.show[section] = saved.show[section];
  for (const name of Object.keys(DEFAULTS.colors))
    if (/^#[0-9a-f]{6}$/i.test(saved.colors?.[name] ?? ""))
      settings.colors[name] = saved.colors[name];
  const [smallest, largest] = WINDOW_RANGE;
  for (const side of ["width", "height"]) {
    const value = saved.window?.[side];
    if (Number.isInteger(value) && value >= smallest && value <= largest)
      settings.window[side] = value;
  }
  return settings;
}

export function saveSettings(settings) {
  try {
    window.localStorage.setItem(SETTINGS_KEY, JSON.stringify(settings));
  } catch {
    // a browser that keeps nothing still shows the settings until the window closes
  }
}
