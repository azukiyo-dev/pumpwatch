// Chooses the page from the address, and keeps the top bar up to date.

import { showCreator, showCreators } from "./creators.js";
import { announce, showLive } from "./live.js";
import { showStrategies } from "./strategies.js";
import { copyButton, find, follow, get, lasting, message, remember, shared } from "./tools.js";
import { showToken } from "./token.js";
import { showWallet, showWallets } from "./wallets.js";

const PAGES = {
  live: showLive,
  strategies: showStrategies,
  wallets: showWallets,
  creators: showCreators,
  token: showToken,
  wallet: showWallet,
  creator: showCreator,
};
const PARENTS = { token: "live", wallet: "wallets", creator: "creators" };
const REFRESH = 2000;

let page = {};
let state = null;
let liveScroll = 0;

function open() {
  const [name, id] = location.hash.slice(1).split("/");
  const known = name in PAGES ? name : "live";
  if (name === "main") return;
  if (page.name === "live") liveScroll = scrollY;
  page.close?.();
  document.title = `${known[0].toUpperCase()}${known.slice(1)} - pumpwatch`;
  for (const link of find("#nav").children) {
    link.toggleAttribute("aria-current", link.hash === `#${PARENTS[known] ?? known}`);
  }
  const main = find("#main");
  main.replaceChildren();
  page = { ...PAGES[known](main, decodeURIComponent(id ?? "")), name: known };
  if (state) page.update?.(state);
  scrollTo(0, known === "live" ? liveScroll : 0);
}

async function refresh() {
  try {
    state = await get("state");
    shared.solUsd = state.sol_usd;
    shared.followed = state.followed;
    showStatus();
    announce(state);
    page.update?.(state);
  } catch (error) {
    find("#status").className = "warn";
    find("#status").textContent = "pumpwatch is stopped";
    if (!state) find("#main").innerHTML = message("pumpwatch does not answer", "Start it again, this page will follow.");
    console.warn(error);
  }
  setTimeout(refresh, REFRESH);
}

function showStatus() {
  const { status, recording } = state;
  const element = find("#status");
  element.className = recording ? "" : "warn";
  if (!recording) {
    element.textContent = "Not recording, start it with: pumpwatch run";
    return;
  }
  const parts = [status.note, `${status.tokens} tokens followed`, `${Math.round(status.trades_per_s)} trades/s`];
  if (status.late_s > 3) parts.push(`${lasting(status.late_s)} late`);
  element.textContent = parts.filter(Boolean).join(", ");
}

// Buttons that exist on several pages

document.addEventListener("click", async event => {
  const button = event.target.closest(".follow, .copy");
  if (button?.matches(".copy")) {
    await navigator.clipboard.writeText(button.dataset.text);
    button.textContent = "Copied";
    setTimeout(() => (button.outerHTML = copyButton(button.dataset.text)), 1500);
  } else if (button) {
    const { wallet } = button.dataset;
    await follow(wallet, button.getAttribute("aria-pressed") !== "true");
    const on = shared.followed.includes(wallet);
    button.setAttribute("aria-pressed", on);
    button.textContent = on ? "Following" : "Follow";
  }
  const row = event.target.closest("tr[data-go]");
  if (row && !event.target.closest("a, button")) location.hash = row.dataset.go;
});

// Theme: the one of the computer, unless another one was chosen

const systemTheme = matchMedia("(prefers-color-scheme: light)");
function setTheme() {
  const theme = remember("theme") ?? (systemTheme.matches ? "light" : "dark");
  document.documentElement.dataset.theme = theme;
  find("#theme").textContent = theme === "light" ? "Dark" : "Light";
}
find("#theme").addEventListener("click", () => {
  remember("theme", document.documentElement.dataset.theme === "light" ? "dark" : "light");
  setTheme();
});
systemTheme.addEventListener("change", setTheme);
setTheme();

// Alerts

function showAlerts() {
  const on = Boolean(remember("alerts"));
  find("#alerts").setAttribute("aria-pressed", on);
  find("#alerts").textContent = on ? "Alerts on" : "Alerts off";
}
find("#alerts").addEventListener("click", async () => {
  const on = !remember("alerts");
  if (on && "Notification" in window && Notification.permission === "default") {
    await Notification.requestPermission();
  }
  remember("alerts", on);
  showAlerts();
});
showAlerts();

addEventListener("hashchange", open);
open();
refresh();
