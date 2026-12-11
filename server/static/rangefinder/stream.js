// Stream Mode (stream.html): one hole at a time, NES-styled, for a stream to capture.
// It reads the same metadata as the rangefinder page or yardage book that opened it, and
// measures with the same MeasurementState. See docs/stream_mode.md.

import { MeasurementState } from "./measure.js";
import { loadSettings, SETTINGS_KEY, saveSettings } from "./settings.js";
import { makeT } from "./strings.js";

const root = document.getElementById("stream");
const t = makeT("stream-strings");
const isBook = root.dataset.kind === "book";

// The zoom levels, in screen pixels per game pixel, and the one a window opens at, which
// fits a hole's width in the window the rangefinder opens.
const ZOOMS = [2, 3, 4];
const DEFAULT_ZOOM = 3;
// Ctrl+wheel takes one step per notch, however many events a notch sends.
const ZOOM_WHEEL_GAP_MS = 150;
// The settings window: its name, so the cog brings back the one already open, and its
// first size, which holds the settings without scrolling on most screens.
const SETTINGS_WINDOW = "nes-open-stream-settings";
const SETTINGS_WINDOW_FEATURES = "popup,width=520,height=900";
// how long after the last resize event the window's size is saved
const RESIZE_SETTLE_MS = 500;
// what the route is outlined in, whatever its colors
const OUTLINE = "#000";
const FONT_FAMILY = "'Press Start 2P', monospace";
const FONT = `16px ${FONT_FAMILY}`;

const el = (id) => document.getElementById(id);
const view = el("stream-view");
const layer = el("stream-layer");
const holeImage = el("stream-hole-image");
const overlay = el("stream-overlay");
const context = overlay.getContext("2d");

const text = {
  hole: (number) => t("stream.script.hole", { number }),
  par: (par) => t("stream.script.par", { par }),
  length: (distance) => t("stream.script.length", { distance }),
  segment: (yards) => t("stream.script.segment", { distance: Math.round(yards) }),
  total: (yards) => t("stream.script.total", { distance: Math.round(yards) }),
  mapTotal: (yards) => t("stream.script.map_total", { distance: Math.round(yards) }),
  totalEmpty: () => t("stream.script.total_empty"),
  zoom: (level) => t("stream.script.zoom", { level }),
  pin: (current, total) => t("stream.script.pin", { current, total }),
  wind: (speed, direction) => t("stream.script.wind", { speed, direction }),
  game: (rom) => {
    if (rom === "nes_open_us") return t("stream.script.game_nes_open");
    if (rom === "mario_open_jp") return t("stream.script.game_mario_open");
    return t("stream.script.game_community");
  },
  originCourse: (course, hole) => t("stream.script.origin_course", { course, hole }),
  originAuthor: (author, name) =>
    name == null
      ? t("stream.script.origin_author_unnamed", { author })
      : t("stream.script.origin_author", { author, name }),
};

function resolveAssetPaths(metadata, metadataUrl) {
  for (const course of Object.values(metadata.courses)) {
    for (const hole of course.holes) {
      hole.image = new URL(hole.image, metadataUrl).href;
      hole.green_image = new URL(hole.green_image, metadataUrl).href;
      hole.flag_images = hole.flag_images.map(
        (path) => new URL(path, metadataUrl).href,
      );
    }
  }
  return metadata;
}

// The course and hole the address names, as the rangefinder's permalink writes them: a
// loose community hole by its slug, any hole by its number.
function startingPlace(metadata) {
  const params = new URLSearchParams(window.location.search);
  const requested = params.get("course");
  const courseId = Object.hasOwn(metadata.courses, requested)
    ? requested
    : Object.keys(metadata.courses)[0];
  const holes = metadata.courses[courseId].holes;
  const wanted = params.get("hole");
  const index = holes.findIndex(
    (hole) => hole.slug === wanted || String(hole.number) === wanted,
  );
  return { courseId, index: Math.max(0, index) };
}

// What the header's top and bottom lines say of where the hole comes from.
function origin(course, hole) {
  if (isBook) {
    const source = hole.source ?? {};
    if (source.rom)
      return {
        game: text.game(source.rom),
        place: text.originCourse(source.course, source.hole),
      };
    return {
      game: text.game(null),
      place: text.originAuthor(source.author, source.name),
    };
  }
  if (course.group_kind === "community")
    return { game: text.game(null), place: text.originAuthor(course.name, hole.name) };
  return {
    game: text.game(course.rom),
    place: text.originCourse(course.name, hole.number),
  };
}

class Stream {
  constructor(metadata, place) {
    this.metadata = metadata;
    this.courseId = place.courseId;
    this.index = place.index;
    this.state = new MeasurementState();
    this.zoom = DEFAULT_ZOOM;
    // where the hole's top-left corner sits in the frame; null until scrolled, for the
    // place a hole opens at
    this.left = null;
    this.top = null;
    this.lastZoomAt = 0;
    // the pictures fetched ahead, by URL, kept so each is asked for once
    this.fetched = new Map();
    this.settings = loadSettings();
    this.wire();
    this.wireSettings();
    this.applySettings();
    this.load();
  }

  get course() {
    return this.metadata.courses[this.courseId];
  }

  get hole() {
    return this.course.holes[this.index];
  }

  wire() {
    holeImage.addEventListener("load", () => this.place());
    layer.addEventListener("click", (event) => {
      const point = this.gamePoint(event);
      this.state.addPoint(point.x, point.y);
      this.draw();
    });
    layer.addEventListener("mousemove", (event) => {
      const point = this.gamePoint(event);
      this.state.setPreviewPoint(point.x, point.y);
      this.draw();
    });
    layer.addEventListener("mouseleave", () => {
      this.state.clearPreviewPoint();
      this.draw();
    });
    root.addEventListener("contextmenu", (event) => {
      if (!layer.contains(event.target)) return;
      event.preventDefault();
      this.clear();
    });
    // not passive, so the wheel moves the hole rather than the page, and Ctrl+wheel
    // zooms the hole rather than the window
    view.addEventListener("wheel", (event) => this.wheel(event), { passive: false });
    el("stream-previous").addEventListener("click", () => this.go(-1));
    el("stream-next").addEventListener("click", () => this.go(1));
    el("stream-green-view").addEventListener("click", () => this.showGreen(true));
    el("stream-hole-view").addEventListener("click", () => this.showGreen(false));
    el("stream-green-close").addEventListener("click", () => this.showGreen(false));
    el("stream-clear").addEventListener("click", () => this.clear());
    el("stream-zoom-in").addEventListener("click", () => this.zoomAtCenter(1));
    el("stream-zoom-out").addEventListener("click", () => this.zoomAtCenter(-1));
    // While Shift+H holds the help open, a click anywhere closes it and does nothing
    // else, so closing it never drops a point or presses a button.
    let closingHelp = false;
    document.addEventListener(
      "pointerdown",
      (event) => {
        closingHelp = root.dataset.help === "open";
        if (!closingHelp) return;
        root.dataset.help = "closed";
        event.preventDefault();
        event.stopPropagation();
      },
      { capture: true },
    );
    for (const type of ["click", "contextmenu", "auxclick"])
      document.addEventListener(
        type,
        (event) => {
          if (!closingHelp) return;
          if (type !== "contextmenu") closingHelp = false;
          event.preventDefault();
          event.stopPropagation();
        },
        { capture: true },
      );
    document.addEventListener("keydown", (event) => {
      if (event.altKey || event.ctrlKey || event.metaKey) return;
      const key = event.key.toLowerCase();
      // Shift+H and Shift+S reach help and the settings with their buttons hidden
      if (event.shiftKey && key === "h") {
        root.dataset.help = root.dataset.help === "open" ? "closed" : "open";
        return;
      }
      if (event.shiftKey && key === "s") {
        this.openSettings();
        return;
      }
      if (event.key === "Escape") root.dataset.help = "closed";
      // on the green of a hole with several pins, Left and Right change the pin;
      // everywhere else they change the hole
      const pins = root.dataset.view === "green" && this.hole.flag_images.length > 1;
      if (event.key === "ArrowLeft") pins ? this.stepPin(-1) : this.go(-1);
      if (event.key === "ArrowRight") pins ? this.stepPin(1) : this.go(1);
      if (key === "g") this.showGreen(root.dataset.view !== "green");
    });
    new ResizeObserver(() => this.place()).observe(view);
  }

  // The cog opens the settings in a window of their own, which saves each change as it
  // is made; this window takes each change up as the browser reports it.
  wireSettings() {
    el("stream-settings-open").addEventListener("click", () => this.openSettings());
    window.addEventListener("storage", (event) => {
      if (event.key !== SETTINGS_KEY && event.key !== null) return;
      this.settings = loadSettings();
      this.applySettings();
    });
    this.rememberSize();
  }

  openSettings() {
    window.open(root.dataset.settingsUrl, SETTINGS_WINDOW, SETTINGS_WINDOW_FEATURES);
  }

  // The window's size is a setting: it opens at the size it was last left, and a resize
  // is saved once the dragging stops. A window the browser opened at another size (a
  // second window, or one opened by its address) is brought to it where the browser
  // lets a page resize its window.
  rememberSize() {
    const { width, height } = this.settings.window;
    if (window.innerWidth !== width || window.innerHeight !== height)
      window.resizeTo(
        width + window.outerWidth - window.innerWidth,
        height + window.outerHeight - window.innerHeight,
      );
    let pending;
    window.addEventListener("resize", () => {
      clearTimeout(pending);
      pending = setTimeout(() => {
        const settings = loadSettings();
        settings.window = { width: window.innerWidth, height: window.innerHeight };
        saveSettings(settings);
        this.settings = settings;
      }, RESIZE_SETTLE_MS);
    });
  }

  // Show the settings on the window.
  applySettings() {
    const settings = this.settings;
    const style = root.style;
    style.setProperty("--stream-header-text", settings.headerText / 100);
    style.setProperty("--stream-total-text", settings.totalText / 100);
    for (const name of ["border", "text", "muted", "accent", "background"])
      style.setProperty(`--stream-${name}`, settings.colors[name]);
    for (const [place, section] of settings.order.entries())
      style.setProperty(`--stream-order-${section}`, place + 1);
    root.dataset.showHeader = settings.show.header;
    root.dataset.showTotal = settings.show.total;
    root.dataset.showMapHole = settings.show.mapHole;
    root.dataset.showMapTotal = settings.show.mapTotal;
    root.dataset.showTopButtons = settings.show.topButtons;
    root.dataset.showBottomButtons = settings.show.bottomButtons;
    style.setProperty("--stream-top-buttons", settings.topButtons / 100);
    style.setProperty("--stream-bottom-buttons", settings.bottomButtons / 100);
    // the frame's size follows from the sections around it
    if (this.course) this.place();
  }

  load() {
    const hole = this.hole;
    this.state.clearPoints();
    this.state.clearPreviewPoint();
    this.left = null;
    this.top = null;
    holeImage.src = hole.image;
    el("stream-green-image").src = hole.green_image;
    this.pin = 0;
    this.showPin();
    const { game, place } = origin(this.course, hole);
    el("stream-game").textContent = game;
    el("stream-origin").textContent = place;
    el("stream-hole").textContent = text.hole(hole.number);
    el("stream-map-hole").textContent = text.hole(hole.number);
    el("stream-par").textContent = text.par(hole.par);
    el("stream-length").textContent = text.length(hole.distance);
    if (hole.wind && el("stream-wind-arrow")) {
      // a direction is an angle byte, clockwise from straight up the map
      el("stream-wind-arrow").style.rotate = `${(hole.wind.direction * 360) / 256}deg`;
      el("stream-wind-text").textContent = text.wind(
        hole.wind.speed,
        hole.wind.compass,
      );
    }
    el("stream-previous").disabled = this.index === 0;
    el("stream-next").disabled = this.index === this.course.holes.length - 1;
    this.place();
    this.fetchAhead();
  }

  // Ask for the holes either side, and their greens, while this one is shown, so the
  // browser has them by the time < or > is pressed and they show at once.
  fetchAhead() {
    for (const index of [this.index - 1, this.index + 1]) {
      const hole = this.course.holes[index];
      if (!hole) continue;
      for (const url of [hole.image, hole.green_image, hole.flag_images[0]]) {
        if (this.fetched.has(url)) continue;
        const image = new Image();
        image.src = url;
        this.fetched.set(url, image);
      }
    }
  }

  // A hole with more than one pin (the rangefinder's, vanilla or community; a seed's
  // has its one) shows one at a time on the green, which Left and Right step through.
  showPin() {
    const flags = this.hole.flag_images;
    el("stream-flag-image").src = flags[this.pin];
    root.dataset.pins = flags.length > 1 ? "many" : "one";
    el("stream-pin").textContent =
      flags.length > 1 ? text.pin(this.pin + 1, flags.length) : "";
  }

  stepPin(step) {
    const total = this.hole.flag_images.length;
    this.pin = (this.pin + step + total) % total;
    this.showPin();
  }

  go(step) {
    const index = this.index + step;
    if (index < 0 || index >= this.course.holes.length) return;
    this.index = index;
    this.load();
  }

  showGreen(green) {
    root.dataset.view = green ? "green" : "hole";
    // every pin's picture, so stepping through them shows each at once
    if (green)
      for (const url of this.hole.flag_images) {
        if (this.fetched.has(url)) continue;
        const image = new Image();
        image.src = url;
        this.fetched.set(url, image);
      }
    this.state.clearPreviewPoint();
    this.draw();
  }

  clear() {
    this.state.clearPoints();
    this.state.clearPreviewPoint();
    this.draw();
  }

  // Where the hole sits at `zoom`, asked for at (left, top): a hole narrower than the
  // frame is centered across it and one shorter sits on its bottom edge, as the tee is at
  // the foot of every hole; a bigger one opens with its foot, tee box and all, on the
  // frame's bottom edge and centered across, and scrolls no further than its edges.
  layout(zoom = this.zoom, left = this.left, top = this.top) {
    const frameWidth = view.clientWidth;
    const frameHeight = view.clientHeight;
    const width = this.hole.width * zoom;
    const height = this.hole.height * zoom;
    const clamp = (value, room) =>
      Math.max(Math.min(0, room), Math.min(Math.max(0, room), value));
    const x =
      width <= frameWidth
        ? (frameWidth - width) / 2
        : clamp(left ?? (frameWidth - width) / 2, frameWidth - width);
    const y =
      height <= frameHeight
        ? frameHeight - height
        : clamp(top ?? frameHeight - height, frameHeight - height);
    return { zoom, width, height, left: Math.round(x), top: Math.round(y) };
  }

  place() {
    const spot = this.layout();
    layer.style.left = `${spot.left}px`;
    layer.style.top = `${spot.top}px`;
    holeImage.style.width = `${spot.width}px`;
    holeImage.style.height = `${spot.height}px`;
    const ratio = window.devicePixelRatio || 1;
    overlay.width = Math.round(spot.width * ratio);
    overlay.height = Math.round(spot.height * ratio);
    overlay.style.width = `${spot.width}px`;
    overlay.style.height = `${spot.height}px`;
    el("stream-zoom").textContent = text.zoom(this.zoom);
    el("stream-zoom-in").disabled = this.zoom === ZOOMS.at(-1);
    el("stream-zoom-out").disabled = this.zoom === ZOOMS[0];
    this.draw();
  }

  // Zoom a step, keeping the spot at (x, y) in the frame where it is.
  zoomStep(step, x, y) {
    const next = ZOOMS[ZOOMS.indexOf(this.zoom) + step];
    if (next === undefined) return;
    const now = this.layout();
    const gameX = (x - now.left) / this.zoom;
    const gameY = (y - now.top) / this.zoom;
    const then = this.layout(next, x - gameX * next, y - gameY * next);
    this.zoom = next;
    this.left = then.left;
    this.top = then.top;
    this.state.clearPreviewPoint();
    this.place();
  }

  zoomAtCenter(step) {
    this.zoomStep(step, view.clientWidth / 2, view.clientHeight / 2);
  }

  wheel(event) {
    event.preventDefault();
    if (root.dataset.view === "green") return;
    const frame = view.getBoundingClientRect();
    if (event.ctrlKey || event.metaKey) {
      if (event.timeStamp - this.lastZoomAt < ZOOM_WHEEL_GAP_MS) return;
      this.lastZoomAt = event.timeStamp;
      this.zoomStep(
        event.deltaY < 0 ? 1 : -1,
        event.clientX - frame.left,
        event.clientY - frame.top,
      );
      return;
    }
    const now = this.layout();
    const across = event.shiftKey ? event.deltaY : event.deltaX;
    const down = event.shiftKey ? 0 : event.deltaY;
    const then = this.layout(this.zoom, now.left - across, now.top - down);
    this.left = then.left;
    this.top = then.top;
    this.place();
  }

  gamePoint(event) {
    const rect = holeImage.getBoundingClientRect();
    return {
      x: ((event.clientX - rect.left) / rect.width) * this.hole.width,
      y: ((event.clientY - rect.top) / rect.height) * this.hole.height,
    };
  }

  draw() {
    const ratio = window.devicePixelRatio || 1;
    context.setTransform(ratio, 0, 0, ratio, 0, 0);
    context.clearRect(0, 0, overlay.width, overlay.height);
    const points = this.state.points.map((point) => this.toScreen(point));
    const legs = this.state.getSegmentDistances();
    const { route, preview: next } = this.settings.colors;
    for (let leg = 0; leg < points.length - 1; leg += 1)
      this.drawLine(points[leg], points[leg + 1], route, false);
    const preview =
      this.state.previewPoint && points.length > 0 && root.dataset.view === "hole";
    if (preview)
      this.drawLine(points.at(-1), this.toScreen(this.state.previewPoint), next, true);
    for (const point of points) this.drawPoint(point);
    for (let leg = 0; leg < points.length - 1; leg += 1)
      this.drawLabel(points[leg], points[leg + 1], text.segment(legs[leg]), route);
    if (preview)
      this.drawLabel(
        points.at(-1),
        this.toScreen(this.state.previewPoint),
        text.segment(this.state.getPreviewDistance()),
        next,
      );
    const measured = this.state.getPointCount() >= 2;
    const total = this.state.calculateTotalDistance();
    el("stream-total").textContent = measured ? text.total(total) : text.totalEmpty();
    // the map's corner shows the total only once there is one
    el("stream-map-total").textContent = measured ? text.mapTotal(total) : "";
    root.dataset.measured = measured;
  }

  toScreen(point) {
    return { x: point.x * this.zoom, y: point.y * this.zoom };
  }

  // a leg in the line's thickness, outlined in black; the next leg dashed, unoutlined
  drawLine(start, end, color, dashed) {
    const width = this.settings.line;
    context.lineCap = "square";
    context.setLineDash(dashed ? [width * 2, width * 1.5] : []);
    if (!dashed) {
      context.strokeStyle = OUTLINE;
      context.lineWidth = width + 4;
      this.stroke(start, end);
    }
    context.strokeStyle = color;
    context.lineWidth = width;
    this.stroke(start, end);
    context.setLineDash([]);
  }

  stroke(start, end) {
    context.beginPath();
    context.moveTo(start.x, start.y);
    context.lineTo(end.x, end.y);
    context.stroke();
  }

  // a square a little wider than the line, outlined in black
  drawPoint(point) {
    const inner = this.settings.line + 2;
    const outer = inner + 6;
    context.fillStyle = OUTLINE;
    context.fillRect(point.x - outer / 2, point.y - outer / 2, outer, outer);
    context.fillStyle = this.settings.colors.route;
    context.fillRect(point.x - inner / 2, point.y - inner / 2, inner, inner);
  }

  // the game's text box at the leg's middle: black, a colored border, a black ring
  drawLabel(start, end, label, color) {
    const size = this.settings.labelText;
    context.font = `${size}px ${FONT_FAMILY}`;
    context.textAlign = "center";
    context.textBaseline = "middle";
    const width = Math.ceil(context.measureText(label).width + size * 1.1);
    const height = Math.round(size * 1.875);
    const x = Math.round((start.x + end.x) / 2 - width / 2);
    const y = Math.round((start.y + end.y) / 2 - height / 2);
    context.fillStyle = OUTLINE;
    context.fillRect(x - 6, y - 6, width + 12, height + 12);
    context.fillStyle = color;
    context.fillRect(x - 3, y - 3, width + 6, height + 6);
    context.fillStyle = OUTLINE;
    context.fillRect(x, y, width, height);
    context.fillStyle = color;
    context.fillText(label, x + width / 2, y + height / 2 + 1);
  }
}

async function start() {
  try {
    const metadataUrl = new URL(root.dataset.metadataUrl, document.baseURI);
    const response = await fetch(metadataUrl);
    if (!response.ok) throw new Error(`metadata request returned ${response.status}`);
    const metadata = resolveAssetPaths(await response.json(), metadataUrl);
    // the labels are drawn on a canvas, which waits for no font
    await document.fonts.load(FONT).catch(() => {});
    new Stream(metadata, startingPlace(metadata));
    root.dataset.state = "ready";
  } catch (error) {
    console.error("Failed to start Stream Mode", error);
    root.dataset.state = "error";
  }
}

start();
