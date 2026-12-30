// Small helpers shared by every page.

export const find = selector => document.querySelector(selector);

class Html {
  constructor(text) {
    this.text = text;
  }
  toString() {
    return this.text;
  }
}

const escape = text => String(text).replace(/[&<>"']/g, char => `&#${char.charCodeAt(0)};`);
const toText = value => {
  if (value instanceof Html) return value.text;
  if (Array.isArray(value)) return value.map(toText).join("");
  return value === null || value === undefined || value === false ? "" : escape(value);
};

// Names and links are chosen by strangers: everything put in a template is escaped.
export const html = (strings, ...values) =>
  new Html(strings.reduce((text, part, i) => text + toText(values[i - 1]) + part));

export async function get(name, options = {}) {
  const query = new URLSearchParams(options).toString();
  const answer = await fetch(`/api/${name}${query && "?" + query}`);
  const value = await answer.json();
  if (!answer.ok) throw new Error(value.error);
  return value;
}

export async function follow(wallet, wanted) {
  const answer = await fetch("/api/follow", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ wallet, follow: wanted }),
  });
  if (answer.ok) shared.followed = (await answer.json()).followed;
}

// What several pages need to know, refreshed all the time
export const shared = { solUsd: null, followed: [], trades: new Map() };

export function remember(name, value) {
  if (value === undefined) {
    try {
      return JSON.parse(localStorage.getItem(`pumpwatch.${name}`));
    } catch {
      return null;
    }
  }
  localStorage.setItem(`pumpwatch.${name}`, JSON.stringify(value));
  return value;
}

// Numbers

export function money(sol) {
  if (sol == null) return "?";
  if (!shared.solUsd) return `${sol >= 100 ? sol.toFixed(0) : sol.toFixed(1)} SOL`;
  const usd = sol * shared.solUsd;
  if (usd >= 1e6) return `$${(usd / 1e6).toFixed(2)}M`;
  if (usd >= 1e3) return `$${(usd / 1e3).toFixed(1)}K`;
  return `$${usd.toFixed(0)}`;
}

export const change = mult => {
  if (mult == null) return "?";
  const percent = (mult - 1) * 100;
  if (percent >= 1000) return `x${mult.toFixed(0)}`;
  return `${percent > -0.5 ? "+" : "-"}${Math.abs(percent).toFixed(0)}%`;
};
export const gain = share => change(1 + share);
export const precise = share => `${share >= 0 ? "+" : "-"}${Math.abs(share * 100).toFixed(1)}%`;
export const percent = share => (share == null ? "?" : `${Math.round(share * 100)}%`);
export const sol = value => `${value > 0 ? "+" : value < 0 ? "-" : ""}${Math.abs(value).toFixed(2)}`;
// Why a strategy sold, in a few words. Prices are compared to the one it bought at.
const SALE_NAMES = { "break even": "break even", "creator sold": "with the creator", time: "time limit", end: "at the end" };
export const saleName = ({ reason, price }) =>
  reason.startsWith("gain") ? `at ${change(price)}` : SALE_NAMES[reason] ?? reason;

export const amount = value => (value >= 0.01 || !value ? value.toFixed(2) : value.toPrecision(1));
export const whole = value => value.toLocaleString("en-US");
export const tone = mult => (mult >= 1.05 ? "up" : mult < 0.95 ? "down" : "");

export function lasting(seconds) {
  if (seconds == null) return "?";
  if (seconds < 90) return `${Math.round(seconds)}s`;
  if (seconds < 5400) return `${Math.round(seconds / 60)}min`;
  if (seconds < 172800) return `${Math.round(seconds / 3600)}h`;
  return `${Math.round(seconds / 86400)} days`;
}

export const ago = unix => `${lasting(Math.max(0, Date.now() / 1000 - unix))} ago`;
export const short = wallet => `${wallet.slice(0, 4)}...${wallet.slice(-4)}`;

// Pieces of page

export const walletLink = wallet => html`<a class="wallet" href="#wallet/${wallet}">${short(wallet)}</a>`;

// What a followed wallet did
const VERBS = { buy: "bought", sell: "sold", launch: "launched" };
export const describe = event => html`${walletLink(event.wallet)} ${VERBS[event.side]}${event.sol != null && ` ${amount(event.sol)} SOL of`}
  <a href="#token/${event.mint}">${event.symbol ?? short(event.mint)}</a> ${ago(event.unix)}`;

export const outside = (url, text) =>
  html`<a class="button" href="${url}" target="_blank" rel="noopener noreferrer">${text}</a>`;

export const figure = (label, value, kind = "") =>
  html`<div class="figure"><dt>${label}</dt><dd class="${kind}">${value}</dd></div>`;

export const message = (title, text = "") =>
  html`<div class="message"><h2>${title}</h2><p>${text}</p></div>`;

export const loading = () =>
  html`<div class="loading" role="status" aria-label="Loading">${Array.from({ length: 8 }, () => html`<i></i>`)}</div>`;

export const followButton = wallet => {
  const on = shared.followed.includes(wallet);
  return html`<button class="button follow" data-wallet="${wallet}" aria-pressed="${on}">${on ? "Following" : "Follow"}</button>`;
};

export const copyButton = text => html`<button class="button copy" data-text="${text}">Copy address</button>`;
