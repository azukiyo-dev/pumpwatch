// Every price is drawn on the same time scale: seconds matter at the launch, minutes later.

import { change, html, lasting, money, shared } from "./tools.js";

const MARKS = [[0, "launch"], [30, "30s"], [180, "3min"], [900, "15min"], [3600, "1h"], [7200, "2h"]];
const scale = seconds => Math.log1p(Math.max(seconds, 0) / 12);
const round = value => Math.round(value * 10) / 10;

export const longest = seconds => [900, 3600, 7200].find(limit => seconds <= limit) ?? 7200;

export const timeScale = (end, left, right) => seconds =>
  round(left + (scale(Math.min(seconds, end)) / scale(end)) * (right - left));

export const marks = end => MARKS.filter(([at]) => at <= end);

// The names of the moments, without those that would overlap on a small screen
export function names(end, x) {
  let last = -Infinity;
  return marks(end).filter(([at]) => {
    const fits = x(at) - last > 58;
    if (fits) last = x(at);
    return fits;
  });
}

// The price does not move between two trades, so the line goes by steps
export function steps(path, x, y) {
  let line = `M${x(path[0][0])},${round(y(path[0][1]))}`;
  for (const [at, mult] of path.slice(1)) line += `H${x(at)}V${round(y(mult))}`;
  return line;
}

function height(path, top, bottom) {
  const values = path.map(point => point[1]);
  const low = Math.min(1, ...values);
  const high = Math.max(...values, low + 0.05);
  return { low, high, y: mult => bottom - ((mult - low) / (high - low)) * (bottom - top) };
}

// Add the present, because the path only has the moments when the price moved
export function upToNow(path, mult, age) {
  const start = path.length ? path : [[0, 1]];
  const last = start[start.length - 1];
  return mult != null && age > last[0] ? [...start, [age, mult]] : start;
}

export function lane(row, path, end, width, spot) {
  const size = 64;
  const x = timeScale(end, 6, width - 8);
  const { y } = height(path, 10, size - 9);
  const line = steps(path, x, y);
  const [at, mult] = path[path.length - 1];
  return html`<svg class="track ${spot.now >= 1.05 ? "up" : ""}" width="${width}" height="${size}" aria-hidden="true">
    ${marks(end).map(([mark]) => html`<path class="mark" d="M${x(mark)},0V${size}"/>`)}
    <path class="under" d="${line}V${size - 9}H${x(path[0][0])}Z"/>
    <path class="price" d="${line}"/>
    ${row.t_dev_sell != null && html`<path class="sold" d="M${x(row.t_dev_sell)},${size - 16}v14"/>`}
    ${row.pings.map(ping => html`<circle class="spot" cx="${x(ping.at)}" cy="${round(y(ping.mult))}" r="5.5"/>`)}
    ${row.status === "live" && html`<circle class="head" cx="${x(at)}" cy="${round(y(mult))}" r="4.5"/>`}
  </svg>`;
}

// The big chart of one token: price on top, trades below

const LABELS = { early: "spotted at 30s", late180: "spotted at 3min", grad: "curve filling up" };

export function tokenChart(token, path, width) {
  const size = 440;
  const [top, bottom, base, right] = [44, 318, 372, width - 74];
  const end = Math.max(path[path.length - 1][0], 60);
  const x = timeScale(end, 0, right);
  const { low, high, y } = height(path, top, bottom);
  const line = steps(path, x, y);
  const levels = ticks(low * token.launch_mcap, high * token.launch_mcap);
  const last = path[path.length - 1];
  const flags = (token.row?.pings ?? []).map(ping => [ping.at, LABELS[ping.tier] ?? "spotted", ""]);
  if (token.t_dev_sell != null) flags.push([token.t_dev_sell, "creator sold", "warn"]);
  flags.sort((a, b) => a[0] - b[0]);

  return html`<svg class="chart" width="${width}" height="${size}" role="img" aria-label="Price of ${token.symbol} since its launch">
    ${levels.map(level => html`<path class="mark" d="M0,${round(y(level / token.launch_mcap))}H${right}"/>
      <text x="${right + 12}" y="${round(y(level / token.launch_mcap)) + 5}">${money(level)}</text>`)}
    ${names(end, x).map(([at, name]) => html`<text x="${x(at)}" y="${size - 8}" ${anchor(x(at), right)}>${name}</text>`)}
    ${bars(token.trades, x, right, base)}
    <path class="axis" d="M0,${base}H${right}"/>
    <path class="under" d="${line}V${bottom}H0Z"/>
    <path class="price" d="${line}"/>
    ${flags.map(([at, name, kind], i) => flag(x(at), name, kind, right, flags.slice(0, i).map(other => x(other[0])), bottom))}
    <circle class="head" cx="${x(last[0])}" cy="${round(y(last[1]))}" r="5"/>
    ${deals(shared.trades.get(token.mint), x, y, last[0])}
    <g class="cursor" visibility="hidden"><path d="M0,${top - 10}V${base + 46}"/><circle r="5"/></g>
  </svg><output class="tip" hidden></output>`;
}

// Where the strategy bought (B) and sold (S)
function deals(trade, x, y, end) {
  if (!trade) return "";
  const mark = (kind, at, price) => html`<g class="deal ${kind}" transform="translate(${x(at)},${round(y(price))})"><circle r="10"/><text y="5" text-anchor="middle">${kind[0].toUpperCase()}</text></g>`;
  return [
    mark("buy", trade.bought_at, trade.price),
    ...trade.sales.map(sale => mark("sell", sale.held == null ? end : trade.bought_at + sale.held, sale.price * trade.price)),
  ];
}

const anchor = (at, right) =>
  at < 20 ? "" : html`text-anchor=${at > right - 20 ? "end" : "middle"}`;

function flag(at, name, kind, right, others, bottom) {
  const width = name.length * 7.4 + 18;
  const left = Math.min(at, right - width);
  const row = others.filter(other => at - other < 140).length;
  const top = row * 24;
  return html`<g class="flag ${kind}"><path d="M${at},${top + 11}V${bottom}"/>
    <rect x="${left}" y="${top}" width="${width}" height="22" rx="11"/><text x="${left + width / 2}" y="${top + 15.5}" text-anchor="middle">${name}</text></g>`;
}

// SOL bought above the line, SOL sold below
function bars(trades, x, right, base) {
  const step = 6;
  const sums = new Map();
  for (const [at, isBuy, amount] of trades) {
    const column = Math.min(Math.floor(x(at) / step), Math.floor(right / step) - 1);
    const sum = sums.get(column) ?? [0, 0];
    sum[isBuy ? 0 : 1] += amount;
    sums.set(column, sum);
  }
  const most = Math.max(...[...sums.values()].flat(), 0.01);
  const tall = (amount, limit) => round(Math.max(Math.sqrt(amount / most) * limit, amount ? 1 : 0));
  return [...sums].map(([column, [bought, sold]]) => {
    const up = tall(bought, 38);
    return html`<rect class="bought" x="${column * step}" y="${round(base - up)}" width="4" height="${up}"/>
      <rect class="sold" x="${column * step}" y="${base}" width="4" height="${tall(sold, 38)}"/>`;
  });
}

// Round values in the money shown on the page
function ticks(low, high) {
  const rate = shared.solUsd ?? 1;
  return roundValues(low * rate, high * rate).map(value => value / rate);
}

function roundValues(low, high) {
  const raw = (high - low) / 4;
  const unit = 10 ** Math.floor(Math.log10(raw));
  const step = [1, 2, 2.5, 5, 10].find(size => size * unit >= raw) * unit;
  const found = [];
  for (let level = Math.ceil(low / step) * step; level <= high; level += step) found.push(level);
  return found;
}

export function followMouse(holder, token, path) {
  const chart = holder.querySelector(".chart");
  const cursor = chart.querySelector(".cursor");
  const tip = holder.querySelector(".tip");
  const right = chart.clientWidth - 74;
  const x = timeScale(Math.max(path[path.length - 1][0], 60), 0, right);
  const { y } = height(path, 44, 318);
  const hide = () => {
    cursor.setAttribute("visibility", "hidden");
    tip.hidden = true;
  };
  chart.addEventListener("pointerleave", hide);
  chart.addEventListener("pointermove", event => {
    const at = event.clientX - chart.getBoundingClientRect().left;
    if (at > right) return hide();
    let point = path[0];
    for (const next of path) {
      if (x(next[0]) > at) break;
      point = next;
    }
    cursor.setAttribute("visibility", "visible");
    cursor.querySelector("path").setAttribute("transform", `translate(${at},0)`);
    cursor.querySelector("circle").setAttribute("cx", at);
    cursor.querySelector("circle").setAttribute("cy", y(point[1]));
    const seconds = 12 * Math.expm1((at / right) * scale(Math.max(path[path.length - 1][0], 60)));
    tip.textContent = `${money(point[1] * token.launch_mcap)}, ${change(point[1])} since launch, after ${lasting(seconds)}`;
    tip.hidden = false;
    tip.style.left = `${Math.min(Math.max(at, 120), right - 120)}px`;
  });
}

// A running total, for a strategy or a wallet

export function totalChart(values, width, size, write) {
  const right = width - 70;
  const low = Math.min(0, ...values);
  const high = Math.max(0, ...values);
  const y = value => round(size - 14 - ((value - low) / (high - low || 1)) * (size - 28));
  const x = i => round((i / Math.max(values.length - 1, 1)) * right);
  const line = values.map((value, i) => `${i ? "L" : "M"}${x(i)},${y(value)}`).join("");
  const last = values[values.length - 1];
  return html`<svg class="chart total ${last >= 0 ? "up" : ""}" width="${width}" height="${size}" aria-hidden="true">
    <path class="axis" d="M0,${y(0)}H${right}"/><text x="${right + 12}" y="${y(0) + 5}">0</text>
    <path class="price" d="${line}"/><circle class="head" cx="${x(values.length - 1)}" cy="${y(last)}" r="4.5"/>
    ${Math.abs(y(last) - y(0)) > 16 && html`<text class="strong" x="${right + 12}" y="${y(last) + 5}">${write(last)}</text>`}
  </svg>`;
}
