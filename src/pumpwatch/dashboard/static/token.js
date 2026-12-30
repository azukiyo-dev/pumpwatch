// Everything about one token.

import { followMouse, tokenChart, upToNow } from "./chart.js";
import { star, starButton } from "./live.js";
import {
  ago, change, copyButton, figure, followButton, get, html, lasting, loading, message, money, outside,
  percent, precise, saleName, shared, tone, walletLink,
} from "./tools.js";

const REFRESH = 4000;

export function showToken(main, mint) {
  let closed = false;
  let timer = null;
  let token = null;
  main.innerHTML = loading();

  async function load() {
    try {
      token = await get("token", { address: mint });
    } catch (error) {
      if (!closed && !token) main.innerHTML = message("Token not found", error.message);
      else if (!closed) timer = setTimeout(load, REFRESH);
      return;
    }
    if (closed) return;
    document.title = `${token.symbol} - pumpwatch`;
    if (token.status === "live") timer = setTimeout(load, REFRESH);
    // Keep the page still while something is being read or selected
    if (!main.querySelector(".tip:not([hidden])") && getSelection().isCollapsed) draw();
  }

  function draw() {
    const age = Date.now() / 1000 - token.launched;
    const path = upToNow(token.path, token.mult, token.status === "live" ? age : 0);
    main.innerHTML = sheet(token);
    const holder = main.querySelector(".canvas");
    holder.innerHTML = tokenChart(token, path, holder.clientWidth);
    followMouse(holder, token, path);
  }

  const onClick = event => {
    const button = event.target.closest(".star");
    if (button) {
      star(mint);
      button.outerHTML = starButton(mint);
    }
  };
  const onKey = event => event.key === "Escape" && (location.hash = "live");
  const onResize = () => token && draw();
  main.addEventListener("click", onClick);
  addEventListener("keydown", onKey);
  addEventListener("resize", onResize);
  load();
  return {
    close() {
      closed = true;
      clearTimeout(timer);
      main.removeEventListener("click", onClick);
      removeEventListener("keydown", onKey);
      removeEventListener("resize", onResize);
    },
  };
}

function sheet(token) {
  const { row, mint } = token;
  const spot = row?.pings[0];
  const state = { live: "followed live", done: "finished", stopped: "not followed anymore" }[token.status];
  const links = Object.entries(row?.links ?? {});
  const warnings = row?.warnings ?? [];
  return html`<article class="sheet">
    <a class="muted" href="#live">All tokens</a>
    <div class="title">
      <div><h1>${token.symbol || "no name"} </h1><p>${token.name}, launched ${ago(token.launched)}, ${state}</p></div>
      <dl class="figures">
        ${figure("Value now", money(token.mult == null ? null : token.mult * token.launch_mcap))}
        ${spot ? figure("Since spotted", change(spot.now), tone(spot.now) === "up" ? "up" : "") : figure("Since launch", change(token.mult), tone(token.mult) === "up" ? "up" : "")}
        ${spot && figure("Best since", spot.best == null || spot.best <= 1.005 ? "none" : change(spot.best))}
        ${row?.peak_s != null && figure("Highest after", lasting(row.peak_s))}
      </dl>
      <div class="links">${starButton(mint)}${outside(`https://pump.fun/coin/${mint}`, "pump.fun")}
        ${outside(`https://solscan.io/token/${mint}`, "Solscan")}
        ${links.map(([name, url]) => outside(url, name))}${copyButton(mint)}</div>
    </div>
    ${warnings.length > 0 && html`<p class="warn">Watch out: ${warnings.join(", ")}.</p>`}
    ${shared.trades.has(mint) && html`<p class="note-line">${deal(shared.trades.get(mint))}</p>`}
    <div class="canvas"></div>
    <div class="parts">
      ${token.moments.length > 0 && html`<section class="wide"><h2>How it went</h2>${history_(token)}</section>`}
      <section><h2>Biggest buyers</h2>${token.buyers.length ? buyers(token) : html`<p class="muted">No trade recorded for this token.</p>`}</section>
      <section><h2>Creator</h2>${creator(token)}</section>
    </div>
  </article>`;
}

// What the strategy tested last did with this token
const deal = ({ bought_at: at, sales, profit }) => html`<a href="#strategies">Your strategy</a> bought after ${lasting(at)}, then sold
  ${sales.map(sale => `${percent(sale.share)} ${saleName(sale)}${sale.held == null ? "" : ` after ${lasting(at + sale.held)}`}`).join(", ")}.
  Result: <b class="${profit > 0 && "up"}">${precise(profit)}</b>`;

function history_({ moments }) {
  const lines = [
    ["Price since launch", moment => change(moment.mult)],
    ["Buyers", moment => moment.buyers],
    ["Sellers", moment => moment.sellers],
    ["Still holding", moment => moment.holding],
    ["SOL bought", moment => moment.bought.toFixed(1)],
    ["SOL sold", moment => moment.sold.toFixed(1)],
  ];
  return html`<div class="table"><table><thead><tr><th></th>${moments.map((moment, i) =>
    html`<th>${i === moments.length - 1 ? "last trade, " : ""}${lasting(moment.age)}</th>`)}</tr></thead>
    <tbody>${lines.map(([name, read]) => html`<tr><td>${name}</td>${moments.map(moment => html`<td>${read(moment)}</td>`)}</tr>`)}</tbody></table></div>`;
}

function buyers({ buyers: found }) {
  return html`<div class="table"><table><thead><tr><th>Wallet</th><th class="left"></th><th>First buy</th><th>Put in</th><th>Got back</th></tr></thead>
    <tbody>${found.map(one => html`<tr><td>${walletLink(one.wallet)}</td>
      <td class="left muted">${one.is_creator ? "creator" : shared.followed.includes(one.wallet) ? "followed" : one.at_launch && "at launch"}</td>
      <td>${one.bought_at == null ? "-" : `after ${lasting(one.bought_at)}`}</td>
      <td>${one.spent.toFixed(2)} SOL</td><td>${one.received ? `${one.received.toFixed(2)} SOL` : html`<span class="muted">nothing yet</span>`}</td></tr>`)}</tbody></table></div>`;
}

function creator({ creator: wallet, record, bundle, dev_sold_sol: sold, t_dev_sell: at }) {
  const lines = [
    ["Tokens launched", record.created],
    ["Wins", record.wins],
    ["Graduated", record.migrated],
    ["Rugs", record.rugs],
    ["Sold from this token", sold ? `${sold.toFixed(2)} SOL after ${lasting(at)}` : "nothing"],
    ["Bought at launch by others", bundle == null ? "?" : percent(bundle)],
  ];
  return html`<div class="table"><table><tbody>
    <tr><td><a class="wallet" href="#creator/${wallet}">${wallet.slice(0, 8)}...${wallet.slice(-8)}</a></td><td>${followButton(wallet)}</td></tr>
    ${lines.map(([name, value]) => html`<tr><td>${name}</td><td>${value}</td></tr>`)}</tbody></table></div>`;
}
