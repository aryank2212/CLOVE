// The CLOVE window: a sidebar with the Assistant (the CLOVE assistant's own
// window, see clove.ts), Flow (dictation, the Notetaker, the statistics, the
// dictionary, the snippets, the styles and their settings) and Notch (every
// setting of Clove Notch), and the page on the right, under its coloured band.
// Port of FlowHub.swift.

import "./hub.css";
import "./glass.css";
import { h, clear } from "../views/dom";
import { t } from "../i18n/i18n";
import { onEvent } from "../core/bridge";
import { FlowBridge, type FlowPrefs, type FlowStatus, type ModelsStatus } from "../core/flow";
import { hero, setWindowShown } from "./hero";
import { icon, keyLabel } from "./ui";
import { CloveFrame, type CloveView } from "./clove";

export type PageId =
  | "clove-today" | "clove-chat" | "clove-activity" | "clove-systems" | "clove-analytics" | "clove-prefs"
  | "dictation" | "notes" | "insights" | "dictionary" | "snippets" | "styles" | "flowsettings"
  | "general" | "pills" | "agents" | "chat" | "voice" | "integrations" | "phone" | "shortcuts";

interface PageDef {
  id: PageId;
  icon: string;
  title: () => string;
  /** The band's line; none for pages that draw their own band. */
  subtitle?: () => string;
}

/** The CLOVE assistant's pages, drawn by its own window in a frame (clove.ts); English only, like the assistant. */
export const CLOVE_PAGES: PageDef[] = [
  { id: "clove-today", icon: "home", title: () => "Today" },
  { id: "clove-chat", icon: "talk", title: () => "Conversation" },
  { id: "clove-activity", icon: "pulse", title: () => "Activity" },
  { id: "clove-systems", icon: "server", title: () => "Systems" },
  { id: "clove-analytics", icon: "gauge", title: () => "Analytics" },
  { id: "clove-prefs", icon: "tune", title: () => "Preferences" },
];

export const FLOW_PAGES: PageDef[] = [
  { id: "dictation", icon: "mic", title: () => t("Dictation") },
  { id: "notes", icon: "record", title: () => t("Notetaker") },
  { id: "insights", icon: "chart", title: () => t("Statistics") },
  { id: "dictionary", icon: "book", title: () => t("Dictionary") },
  { id: "snippets", icon: "bolt", title: () => t("Snippets") },
  { id: "styles", icon: "text", title: () => t("Styles") },
  { id: "flowsettings", icon: "sliders", title: () => t("Settings") },
];

export const NOTCH_PAGES: PageDef[] = [
  { id: "general", icon: "gear", title: () => t("General"), subtitle: () => t("CLOVE, his sounds and how Clove Notch behaves.") },
  { id: "pills", icon: "grid", title: () => t("Active pills"), subtitle: () => t("The pills shown in Clove Notch, their order and their colours.") },
  { id: "agents", icon: "terminal", title: () => t("Agents"), subtitle: () => t("Claude Code, Codex and the other agents CLOVE follows.") },
  { id: "chat", icon: "chat", title: () => t("Chat"), subtitle: () => t("The AI of Clove Notch's chat, with your own keys.") },
  { id: "voice", icon: "wave", title: () => "OK CLOVE" },
  { id: "integrations", icon: "puzzle", title: () => t("Integrations"), subtitle: () => t("Stripe, GitHub, Vercel, n8n, Notion and the rest.") },
  { id: "phone", icon: "phone", title: () => t("Android phone"), subtitle: () => t("Your agents and their approvals on your Android phone, over your Wi-Fi.") },
  { id: "shortcuts", icon: "keyboard", title: () => t("Shortcuts"), subtitle: () => t("The keys that open Clove Notch and its actions.") },
];

const ALL = [...CLOVE_PAGES, ...FLOW_PAGES, ...NOTCH_PAGES];
const cloveView = (page: PageId): CloveView | null => (page.startsWith("clove-") ? (page.slice(6) as CloveView) : null);

/** The colour of each page's tile in the sidebar, as in the Mac's System Settings (glass.css draws it). */
const TILES: Record<PageId, string> = {
  "clove-today": "#FB923C", "clove-chat": "#FF9F0A", "clove-activity": "#FF375F", "clove-systems": "#32ADE6", "clove-analytics": "#30D158", "clove-prefs": "#8E8E93",
  dictation: "#FF453A", notes: "#0A84FF", insights: "#30D158", dictionary: "#A259FF", snippets: "#F5A623",
  styles: "#FF2D92", flowsettings: "#8E8E93",
  general: "#8E8E93", pills: "#5E5CE6", agents: "#0A84FF", chat: "#E07950", voice: "#FF9F0A",
  integrations: "#7C5CFF", phone: "#30D158", shortcuts: "#636366",
};

/** A range input's white fill, as far as its value (glass.css draws it from --fill). */
function fillRange(el: HTMLInputElement) {
  const min = Number(el.min || 0);
  const max = Number(el.max || 100);
  const pct = max > min ? ((Number(el.value) - min) / (max - min)) * 100 : 0;
  el.style.setProperty("--fill", `${Math.max(0, Math.min(100, pct))}%`);
}

/** What a page gets to draw itself and reach the rest of the window. */
export interface HubContext {
  status: FlowStatus;
  navigate(page: PageId): void;
  /** Reads the status again (prefs, models) and redraws the sidebar's line. */
  refresh(): Promise<FlowStatus>;
  /** Saves new preferences and keeps them as the window's. */
  setPrefs(change: (p: FlowPrefs) => void): Promise<void>;
  /** The band of a page, its CLOVEs walking. */
  hero(page: PageId, title: string, subtitle: string | null, actions?: HTMLElement[], compact?: boolean): HTMLElement;
  /** Set by a page: called when the page is left. */
  onLeave?: () => void;
}

export type FlowPageRenderer = (container: HTMLElement, ctx: HubContext) => void | Promise<void>;

export interface HubOptions {
  version: string;
  flowPages: Partial<Record<PageId, FlowPageRenderer>>;
  /** Draws Clove Notch's settings for one of the Notch pages into `container`. */
  renderNotch(page: PageId, container: HTMLElement): Promise<void>;
}

const DEFAULT_STATUS: FlowStatus = {
  prefs: {
    enabled: false, key: "right_ctrl", edge: "bottom", mic: "", keepDays: 30, cleanup: false,
    defaultStyle: "natural", summaryEngine: "claude", openAtLaunch: true, voice: false, voiceOutput: "system", voiceGender: "female",
  },
  models: { parakeet: { state: "missing" }, downloadMb: 700 },
  keys: "ok",
  hasClaudeKey: false,
  mics: [],
  platform: navigator.userAgent.includes("Windows") ? "windows" : "linux",
  autostarted: false,
};

export async function startHub(root: HTMLElement, opts: HubOptions) {
  document.body.classList.add("hub-window");
  // The window is created hidden and only shown and hidden afterwards: its
  // canvases animate only while it is on screen (#792).
  const items = new Map<PageId, HTMLElement>();
  const counts = new Map<PageId, HTMLElement>();
  // Declared before anything that can be called back (a frame's view, the window shown) reads it.
  let current: PageId = "clove-today";
  // The sidebar's selection: one lozenge that glides to the item picked.
  const glide = h("div", { class: "hub-glide", "aria-hidden": "true" });
  let glided = false;
  function mark(animate = true) {
    for (const [id, el] of items) el.classList.toggle("on", id === current);
    const on = items.get(current);
    // Not laid out yet (the window is still hidden): placed once it is.
    if (!on || on.offsetHeight === 0) return;
    glide.classList.toggle("instant", !animate || !glided);
    glide.style.transform = `translateY(${on.offsetTop}px)`;
    glide.style.height = `${on.offsetHeight}px`;
    glide.style.opacity = "1";
    glided = true;
  }
  const clove = new CloveFrame(
    (view) => {
      current = `clove-${view}` as PageId;
      mark();
    },
    (count) => {
      const badge = counts.get("clove-activity");
      if (!badge) return;
      badge.textContent = count > 9 ? "9+" : String(count);
      badge.hidden = count === 0;
    },
  );
  const windowShown = (shown: boolean) => {
    setWindowShown(shown);
    clove.setWindowShown(shown);
    if (shown) requestAnimationFrame(() => mark(false));
  };
  await onEvent<boolean>("hub-visible", windowShown);
  const shown = await FlowBridge.hubShown();
  if (shown !== null) windowShown(shown);
  let status: FlowStatus = (await FlowBridge.status()) ?? DEFAULT_STATUS;
  const statusLine = h("div", { class: "hub-status" });
  const scroll = h("div", { class: "hub-scroll" });
  let rendering = 0;
  /** The page last drawn in the panel. */
  let shownPage: PageId | null = null;

  const ctx: HubContext = {
    get status() {
      return status;
    },
    navigate: (page) => void show(page),
    refresh: async () => {
      status = (await FlowBridge.status()) ?? status;
      drawStatus();
      return status;
    },
    setPrefs: async (change) => {
      const next = { ...status.prefs };
      change(next);
      status = { ...status, prefs: next };
      drawStatus();
      await FlowBridge.setPrefs(next);
    },
    hero: (page, title, subtitle, actions = [], compact = false) => hero(page, title, subtitle, actions, compact),
  };

  function drawStatus() {
    clear(statusLine);
    const models = status.models.parakeet.state;
    let color = "#6b7079";
    let text: string;
    if (!status.prefs.enabled) {
      text = t("Dictation is off");
    } else if (models !== "ready") {
      color = "#f7b32b";
      text = models === "downloading" ? t("Downloading the voice model…") : t("Download the voice model to dictate");
    } else if (status.keys !== "ok" && status.keys !== "wayland") {
      color = "#f7b32b";
      text = t("Use the pill's microphone to dictate");
    } else {
      color = "#34d399";
      text = t("Ready · hold {0}", { 0: keyLabel(status.keys === "wayland" ? "wayland" : status.prefs.key, status.platform) });
    }
    statusLine.append(h("i", { class: "dot", style: `background:${color}` }), h("span", { text }));
  }

  async function show(page: PageId) {
    const def = ALL.find((p) => p.id === page) ?? FLOW_PAGES[0];
    ctx.onLeave?.();
    ctx.onLeave = undefined;
    current = def.id;
    mark();
    const token = ++rendering;
    const view = cloveView(def.id);
    if (view) {
      shownPage = def.id;
      scroll.hidden = true;
      clove.show(view);
      return;
    }
    clove.hide();
    scroll.hidden = false;
    const page_ = h("div", { class: "hub-page" });
    const renderer = opts.flowPages[def.id];
    if (renderer) {
      await renderer(page_, ctx);
    } else {
      page_.append(hero(def.id, def.title(), def.subtitle?.() ?? null));
      const container = h("div", { id: "settings-root" });
      page_.append(container);
      await opts.renderNotch(def.id, container);
    }
    if (token !== rendering) return;
    // A page drawn again after one of its settings changed stays where it was scrolled, and still;
    // a page arrived on rises into place.
    const again = def.id === shownPage;
    const top = again ? scroll.scrollTop : 0;
    shownPage = def.id;
    if (!again) {
      page_.classList.add("entering");
      window.setTimeout(() => page_.classList.remove("entering"), 700);
    }
    clear(scroll);
    scroll.append(page_);
    scroll.scrollTop = top;
  }

  // ── The sidebar ──
  const side = h("nav", { class: "hub-side" });
  // No logo (Orange): the wordmark alone.
  side.append(glide, h("div", { class: "hub-brand" }, h("span", { text: "CLOVE" })));
  const group = (title: string, pages: PageDef[]) => {
    side.append(h("div", { class: "hub-group", text: title }));
    for (const p of pages) {
      const b = h("button", { class: "hub-item", onclick: () => void show(p.id) });
      b.append(h("span", { class: "hub-ic", style: `--tile:${TILES[p.id]}` }, icon(p.icon)), h("span", { text: p.title() }));
      if (p.id === "clove-activity") {
        const badge = h("span", { class: "hub-count", "aria-label": "needs attention" });
        badge.hidden = true;
        counts.set(p.id, badge);
        b.append(badge);
      }
      items.set(p.id, b);
      side.append(b);
    }
  };
  group("Assistant", CLOVE_PAGES);
  group("Flow", FLOW_PAGES);
  group(t("Notch"), NOTCH_PAGES);
  side.append(h("div", { class: "spacer" }), statusLine, h("div", { class: "hub-version", text: `CLOVE ${opts.version}` }));

  clear(root);
  root.append(side, h("main", { class: "hub-panel" }, clove.el, scroll));
  drawStatus();
  // Sliders show their fill from the start, and follow the thumb.
  const fillAll = () => root.querySelectorAll<HTMLInputElement>('input[type="range"]').forEach(fillRange);
  new MutationObserver(fillAll).observe(root, { childList: true, subtree: true });
  root.addEventListener("input", (e) => {
    if (e.target instanceof HTMLInputElement && e.target.type === "range") fillRange(e.target);
  });
  // The selection follows its item if the sidebar's layout moves (the wordmark's font arriving, a resize).
  new ResizeObserver(() => mark(false)).observe(side);
  void document.fonts?.ready.then(() => mark(false));
  await show(current);

  void onEvent<string>("hub-page", (page) => {
    const id = (page === "settings" ? "flowsettings" : page === "assistant" ? "clove-today" : page) as PageId;
    if (ALL.some((p) => p.id === id)) void show(id);
  });
  void onEvent<FlowPrefs>("flow-prefs", (prefs) => {
    status = { ...status, prefs };
    drawStatus();
  });
  void onEvent<ModelsStatus>("speech-models", (models) => {
    status = { ...status, models };
    drawStatus();
  });
  return {
    redraw: () => void show(current),
    current: () => current,
  };
}
