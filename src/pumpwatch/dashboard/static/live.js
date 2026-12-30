// The Live page: one lane per token, all on the same time scale.

import { lane, longest, names, timeScale, upToNow } from "./chart.js";
import { ago, change, describe, find, html, message, money, remember, short, tone, whole } from "./tools.js";

const SPOTTED = { all: "Any time", early: "30s", late180: "3min", grad: "Curve filling" };
const SHOWN = { all: "All", live: "Moving", done: "Finished", starred: "Starred" };
const SORTS = {
  recent: ["Newest first", row => row.spot.unix],
  now: ["Up the most now", row => row.spot.now ?? 0],
  best: ["Best since spotted", row => row.spot.best ?? 0],
  value: ["Highest value", row => row.mcap ?? 0],
  buyers: ["Most buyers", row => row.buyers],
  holding: ["Most holders", row => row.holding ?? 0],
};
const STEP = 60;
const STAR =
  "M239 97a16 16 0 0 0-14-11l-59-5-23-55a16 16 0 0 0-30 0L90 81l-59 5a16 16 0 0 0-9 28l45 39-14 58a16 16 0 0 0 24 17l51-31 51 31a16 16 0 0 0 24-17l-14-58 45-39a16 16 0 0 0 5-17Z";

const choice = { spotted: "all", shown: "all", safe: false, sort: "recent", search: "", ...remember("choice") };
let starred = new Set(remember("starred") ?? []);
let limit = STEP;

export const isStarred = mint => starred.has(mint);
export function star(mint) {
  starred.delete(mint) || starred.add(mint);
  remember("starred", [...starred]);
}
export const starButton = mint =>
  html`<button class="star" data-mint="${mint}" aria-pressed="${isStarred(mint)}" aria-label="Star">
    <svg width="22" height="22" viewBox="0 0 256 256"><path d="${STAR}"/></svg></button>`;

function matches(row) {
  const wanted = choice.search.trim().toLowerCase();
  return (
    (choice.spotted === "all" || row.pings.some(ping => ping.tier === choice.spotted)) &&
    (choice.shown === "all" || (choice.shown === "starred" ? isStarred(row.mint) : row.status === choice.shown)) &&
    (!choice.safe || !row.warnings.length) &&
    (!wanted || [row.symbol, row.mint, row.creator].some(text => String(text).toLowerCase().includes(wanted)))
  );
}

// The numbers start from the moment chosen in the filter, or from the first time
function prepare(row) {
  const spot = row.pings.find(ping => ping.tier === choice.spotted) ?? row.pings[0];
  return { ...row, spot, mcap: row.mult == null ? spot.mcap : row.mult * row.launch_mcap };
}

const choices = (name, options) => html`<div class="choice" data-name="${name}" role="group">
  ${Object.entries(options).map(([value, text]) =>
    html`<button data-value="${value}" aria-pressed="${choice[name] === value}">${text}</button>`)}</div>`;

export function showLive(main) {
  main.innerHTML = html`<div class="tools">
      <input type="search" id="search" placeholder="Token, address or creator" aria-label="Search" value="${choice.search}">
      ${choices("shown", SHOWN)}
      <div class="pair"><span class="muted">Spotted at</span>${choices("spotted", SPOTTED)}</div>
      <label><input type="checkbox" id="safe" ${choice.safe && "checked"}> Hide risky</label>
      <select id="sort" class="end" aria-label="Sort">${Object.entries(SORTS).map(([value, [text]]) =>
        html`<option value="${value}" ${choice.sort === value && "selected"}>${text}</option>`)}</select>
    </div>
    <div class="note"><p id="summary"></p>
      <p class="legend"><svg width="14" height="14"><circle class="spot" cx="7" cy="7" r="5"/></svg> spotted
        <svg width="4" height="14"><path class="sold" d="M2,0V14"/></svg> creator sold</p></div>
    <div class="lanes">
      <div class="head"><span></span><span>Token</span><span id="axis"></span>
        <span>Now</span><span>Best</span><span>Holding</span><span>Watch out</span></div>
      <div id="lanes"></div>
    </div>
    <div class="tools"><button class="button" id="more" hidden>Show more</button></div>`;

  const page = { state: null, drawn: new Map(), update: state => render(page, state) };
  const change = (name, value) => {
    choice[name] = value;
    remember("choice", { ...choice, search: "" });
    limit = STEP;
    if (page.state) render(page, page.state);
  };
  for (const group of main.querySelectorAll(".choice")) {
    group.addEventListener("click", event => {
      const button = event.target.closest("button");
      if (!button) return;
      for (const other of group.children) other.setAttribute("aria-pressed", other === button);
      change(group.dataset.name, button.dataset.value);
    });
  }
  find("#search").addEventListener("input", event => change("search", event.target.value));
  find("#safe").addEventListener("change", event => change("safe", event.target.checked));
  find("#sort").addEventListener("change", event => change("sort", event.target.value));
  find("#more").addEventListener("click", () => {
    limit += STEP;
    render(page, page.state);
  });
  find("#lanes").addEventListener("click", event => {
    const button = event.target.closest(".star");
    if (!button) return;
    star(button.dataset.mint);
    render(page, page.state);
  });
  const resized = () => page.state && render(page, page.state);
  addEventListener("resize", resized);
  page.close = () => removeEventListener("resize", resized);
  return page;
}

function render(page, state) {
  page.state = state;
  const rows = state.rows.filter(matches).map(prepare);
  const order = SORTS[choice.sort][1];
  rows.sort((a, b) => order(b) - order(a));
  const now = Date.now() / 1000;
  const paths = new Map(rows.map(row => [row, upToNow(row.path, row.mult, row.status === "live" ? now - row.launched : 0)]));
  const shown = rows.slice(0, limit);
  const end = longest(Math.max(900, ...shown.map(row => paths.get(row).at(-1)[0])));

  const axis = find("#axis");
  const phone = getComputedStyle(axis).display === "none";
  const width = phone ? find("#lanes").clientWidth - 32 : axis.clientWidth;
  const x = timeScale(end, 6, width - 8);
  axis.innerHTML = html`<svg width="${width}" height="22">${names(end, x).map(([at, name]) =>
    html`<text x="${x(at)}" y="17" text-anchor="${at ? (at === end ? "end" : "middle") : "start"}">${name}</text>`)}</svg>`;

  summarize(state, rows.length);
  find("#more").hidden = rows.length <= limit;
  const holder = find("#lanes");
  if (!shown.length) {
    page.drawn.clear();
    holder.innerHTML = state.rows.length
      ? message("No token matches", "Change the filters above to see more.")
      : message("Waiting for the first token", state.recording
        ? "pumpwatch listens to every launch. A token shows up here once it is 30 seconds old with 15 buyers, usually within a few minutes."
        : "Nothing was recorded in this folder yet. Start with: pumpwatch run, or try: pumpwatch demo");
    return;
  }

  // Only touch the lanes that changed, so the page stays calm under the mouse
  if (!page.drawn.size) holder.replaceChildren();
  const first = !page.drawn.size;
  const drawn = new Map();
  shown.forEach((row, index) => {
    const inside = String(cells(row, paths.get(row), end, width));
    let { element, text } = page.drawn.get(row.mint) ?? {};
    if (!element) {
      element = document.createElement("article");
      if (!first && now - row.spot.unix < 10) element.classList.add("fresh");
    }
    if (text !== inside) element.innerHTML = inside;
    element.classList.add("lane");
    for (const status of ["live", "done", "stopped"]) element.classList.toggle(status, row.status === status);
    if (holder.children[index] !== element) holder.insertBefore(element, holder.children[index] ?? null);
    drawn.set(row.mint, { element, text: inside });
  });
  while (holder.children.length > shown.length) holder.lastChild.remove();
  page.drawn = drawn;
}

function cells(row, path, end, width) {
  const { spot } = row;
  const when = { live: ago(spot.unix), done: "finished", stopped: "not followed anymore" }[row.status];
  return html`${starButton(row.mint)}
    <a class="open" href="#token/${row.mint}"><b>${row.symbol || "no name"}</b><small>${money(row.mcap)}, ${when}</small></a>
    <div class="track-cell">${lane(row, path, end, width, spot)}</div>
    <span class="number now ${tone(spot.now) === "up" && "up"}">${change(spot.now)}</span>
    <span class="number muted">${spot.best == null ? "?" : spot.best <= 1.005 ? "none" : change(spot.best)}</span>
    <span class="number muted">${row.holding ?? "?"} of ${row.buyers}</span>
    <span class="warn">${row.migrated && html`<span class="up">graduated </span>`}${row.warnings.join(", ")}</span>`;
}

function summarize(state, count) {
  const parts = [`${whole(count)} ${count === 1 ? "token" : "tokens"}.`];
  if (state.settled >= 5) {
    parts.push(`${state.went_up} of the ${state.settled} spotted more than 15 minutes ago went up by 50% or more.`);
  }
  find("#summary").innerHTML = html`${parts.join(" ")} ${state.events.slice(0, 1).map(event => html`<br>${describe(event)}`)}`;
}

// Sound and notification for each new token that passes the filters

const MOST_AT_ONCE = 3;
const eventId = event => `${event.unix}${event.wallet}${event.mint}${event.side}`;
let known = null;

export function announce(state) {
  const seen = new Set([
    ...state.rows.flatMap(row => row.pings.map(ping => row.mint + ping.tier)),
    ...state.events.map(eventId),
  ]);
  const before = known;
  known = seen;
  if (!before || !remember("alerts")) return;
  const news = [];
  for (const row of state.rows.filter(matches)) {
    const ping = row.pings.find(({ tier }) => !before.has(row.mint + tier));
    if (ping) news.push([row.symbol, `${row.buyers} buyers, ${row.holding} still holding, ${money(ping.mcap)}`, row.mint]);
  }
  for (const event of state.events) {
    if (!before.has(eventId(event))) news.push(["Followed wallet", plain(describe(event)), event.mint]);
  }
  if (!news.length) return;
  beep();
  if (!("Notification" in window) || Notification.permission !== "granted") return;
  for (const [title, body, mint] of news.slice(0, MOST_AT_ONCE)) {
    const shown = new Notification(title, { body, tag: mint, icon: "icon.svg" });
    shown.onclick = () => {
      focus();
      location.hash = `token/${mint}`;
      shown.close();
    };
  }
}

const plain = text =>
  new DOMParser().parseFromString(text, "text/html").body.textContent.replace(/\s+/g, " ").trim();

let sound = null;
function beep() {
  sound ??= new AudioContext();
  const tone = sound.createOscillator();
  const volume = sound.createGain();
  tone.connect(volume).connect(sound.destination);
  tone.frequency.setValueAtTime(660, sound.currentTime);
  tone.frequency.setValueAtTime(880, sound.currentTime + 0.09);
  volume.gain.setValueAtTime(0.12, sound.currentTime);
  volume.gain.exponentialRampToValueAtTime(0.001, sound.currentTime + 0.35);
  tone.start();
  tone.stop(sound.currentTime + 0.35);
}
