// Stream Mode's settings window (stream_settings.html). Every change is saved as it is
// made, and the Stream Mode window, which follows the browser's storage, shows it at
// once; Save saves again, for the streamer who wants to press it. See
// docs/stream_mode.md.

import {
  DEFAULTS,
  loadSettings,
  PERCENTAGES,
  SECTIONS,
  SETTINGS_KEY,
  saveSettings,
} from "./settings.js";
import { makeT } from "./strings.js";

const t = makeT("stream-strings");
const form = document.getElementById("stream-settings");
const actions = document.getElementById("stream-settings-actions");
const sections = document.getElementById("stream-sections");
// how long the saved notice stays after Save is pressed
const SAVED_NOTICE_MS = 2000;

let settings = loadSettings();
let savedNotice;

// Show the settings in the controls.
function show() {
  for (const input of form.querySelectorAll("[data-setting]"))
    input.value = settings[input.dataset.setting];
  for (const output of form.querySelectorAll("[data-shows]")) {
    const value = settings[output.dataset.shows];
    output.textContent = PERCENTAGES.has(output.dataset.shows)
      ? t("stream.script.percent", { value })
      : t("stream.script.pixels", { value });
  }
  for (const input of form.querySelectorAll("[data-color]"))
    input.value = settings.colors[input.dataset.color];
  for (const input of form.querySelectorAll("[data-show]"))
    input.checked = settings.show[input.dataset.show];
  for (const section of settings.order)
    sections.append(sections.querySelector(`[data-section="${section}"]`));
  for (const [place, item] of [...sections.children].entries()) {
    item.querySelector('[data-move="-1"]').disabled = place === 0;
    item.querySelector('[data-move="1"]').disabled = place === SECTIONS.length - 1;
  }
}

function change() {
  saveSettings(settings);
  show();
}

for (const input of form.querySelectorAll("[data-setting]"))
  input.addEventListener("input", () => {
    settings[input.dataset.setting] = Number(input.value);
    change();
  });
for (const input of form.querySelectorAll("[data-color]"))
  input.addEventListener("input", () => {
    settings.colors[input.dataset.color] = input.value;
    change();
  });
for (const input of form.querySelectorAll("[data-show]"))
  input.addEventListener("change", () => {
    settings.show[input.dataset.show] = input.checked;
    change();
  });
for (const button of form.querySelectorAll("[data-move]"))
  button.addEventListener("click", () => {
    const order = settings.order;
    const from = order.indexOf(button.closest("li").dataset.section);
    const to = from + Number(button.dataset.move);
    if (to < 0 || to >= order.length) return;
    [order[from], order[to]] = [order[to], order[from]];
    change();
    // the button moved with its section; keep it focused, or the next one if it is
    // now disabled at the end of the list
    (button.disabled
      ? button.parentElement.querySelector("[data-move]:not(:disabled)")
      : button
    )?.focus();
  });

// Save, which autosaving has already done, and say so for a moment.
document.getElementById("stream-settings-save").addEventListener("click", () => {
  saveSettings(settings);
  actions.dataset.state = "saved";
  clearTimeout(savedNotice);
  savedNotice = setTimeout(() => {
    if (actions.dataset.state === "saved") actions.dataset.state = "idle";
  }, SAVED_NOTICE_MS);
});

// Restoring the defaults asks first.
document.getElementById("stream-settings-restore").addEventListener("click", () => {
  actions.dataset.state = "confirming";
  document.getElementById("stream-settings-restore-no").focus();
});
document.getElementById("stream-settings-restore-yes").addEventListener("click", () => {
  // every setting but the window's size, which is where the streamer last left it
  settings = { ...structuredClone(DEFAULTS), window: settings.window };
  change();
  actions.dataset.state = "idle";
  document.getElementById("stream-settings-restore").focus();
});
document.getElementById("stream-settings-restore-no").addEventListener("click", () => {
  actions.dataset.state = "idle";
  document.getElementById("stream-settings-restore").focus();
});

document.getElementById("stream-settings-close").addEventListener("click", () => {
  window.close();
});

// a second settings window, or another tab, changing them too
window.addEventListener("storage", (event) => {
  if (event.key !== SETTINGS_KEY && event.key !== null) return;
  settings = loadSettings();
  show();
});

show();
