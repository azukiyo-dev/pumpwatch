// Who makes money, and how fast they buy.

import { marks, names, timeScale, totalChart } from "./chart.js";
import {
  ago, copyButton, describe, figure, find, followButton, get, html, lasting, loading, message, outside, percent,
  remember, short, sol, walletLink, whole,
} from "./tools.js";

const END = 3600;
const choice = { minimum: 10, slow: false, ...remember("wallets") };

export function showWallets(main) {
  main.innerHTML = html`<section class="intro" id="followed" hidden></section>
    <form class="tools">
      <input type="search" id="search" placeholder="Address of a wallet" aria-label="Address of a wallet">
      <label>At least <input type="number" id="minimum" min="2" max="1000" value="${choice.minimum}"> tokens traded</label>
      <label><input type="checkbox" id="slow" ${choice.slow && "checked"}> Slow enough to follow by hand</label>
    </form>
    <div id="list">${loading()}</div>`;
  let turn = 0;
  let found = null;
  let closed = false;

  async function load() {
    const mine = ++turn;
    try {
      const answer = await get("wallets", { min_tokens: choice.minimum || 10, slow: choice.slow ? 1 : 0 });
      if (closed || mine !== turn) return;
      found = answer;
      draw();
    } catch (error) {
      if (!closed && mine === turn) find("#list").innerHTML = message("No wallet to show yet", error.message);
    }
  }
  function draw() {
    if (!found) return;
    find("#list").innerHTML = list(found, 0);
    const width = find("#axis").clientWidth;
    find("#list").innerHTML = list(found, width || find("#list").clientWidth - 32);
  }

  main.querySelector("form").addEventListener("submit", event => {
    event.preventDefault();
    const address = find("#search").value.trim();
    if (address) location.hash = `wallet/${address}`;
  });
  find("#minimum").addEventListener("change", event => {
    choice.minimum = Math.max(2, Number(event.target.value) || 10);
    remember("wallets", choice);
    load();
  });
  find("#slow").addEventListener("change", event => {
    choice.slow = event.target.checked;
    remember("wallets", choice);
    load();
  });
  addEventListener("resize", draw);
  load();
  let shown = "";
  return {
    update(state) {
      const followed = String(showFollowed(state));
      find("#followed").hidden = !state.followed.length;
      if (followed !== shown) find("#followed").innerHTML = shown = followed;
    },
    close() {
      closed = true;
      removeEventListener("resize", draw);
    },
  };
}

function showFollowed({ followed, events }) {
  return html`<h2>Wallets you follow</h2><p class="followed">${followed.map(walletLink)}</p>
    ${events.length ? html`<ul>${events.slice(0, 6).map(event => html`<li>${describe(event)}</li>`)}</ul>`
      : html`<p class="muted">Their next trades and launches will show up here.</p>`}`;
}

function list(found, width) {
  const note = html`<p class="note">${whole(found.wallets)} wallets in the last 24 hours recorded. ${whole(found.active)} traded ${choice.minimum} tokens or more, ${whole(found.winners)} of them made money.
    ${found.shown > found.rows.length && `The first ${found.rows.length} are shown.`} Each bar goes from their usual first buy to their usual last sale.</p>`;
  if (!found.rows.length) return html`${note}${message("No wallet matches", "Lower the number of tokens, or record for longer.")}`;
  const x = timeScale(END, 8, Math.max(width - 10, 20));
  return html`${note}<div class="lanes people"><div class="head"><span>Wallet</span><span id="axis">${width > 0 && html`<svg width="${width}" height="22">${names(END, x).map(([at, name]) =>
      html`<text x="${x(at)}" y="17" text-anchor="${at === END ? "end" : at ? "middle" : "start"}">${name}</text>`)}</svg>`}</span>
      <span>Profit</span><span>Tokens</span><span>Winning</span><span>Put in</span></div>
    ${width > 0 && found.rows.map(row => html`<article class="lane"><a class="open" href="#wallet/${row.address}"><b>${short(row.address)}</b></a>
      <div class="track-cell"><svg width="${width}" height="50" role="img" aria-label="Buys after ${lasting(row.delay)}, holds ${lasting(row.hold)}">
        ${marks(END).map(([at]) => html`<path class="mark" d="M${x(at)},0V50"/>`)}
        <path class="span ${row.profit > 0 && "up"}" d="M${x(row.delay)},25H${Math.max(x(row.delay + (row.hold ?? 0)), x(row.delay) + 0.1)}"/></svg></div>
      <span class="number ${row.profit > 0 && "up"}">${sol(row.profit)} SOL</span><span class="number muted">${row.tokens}</span>
      <span class="number muted">${percent(row.winning)}</span><span class="number muted">${row.spent.toFixed(1)} SOL</span></article>`)}</div>`;
}

export function showWallet(main, address) {
  let closed = false;
  let wallet = null;
  main.innerHTML = loading();
  const draw = () => {
    if (!wallet) return;
    main.innerHTML = html`<article class="sheet"><a class="muted" href="#wallets">All wallets</a>
      <div class="title"><div><h1>${short(address)}</h1><p>What this wallet did in the last 24 hours recorded</p></div>
        <dl class="figures">${figure("Profit", `${sol(wallet.profit)} SOL`, wallet.profit > 0 ? "up" : "")}${figure("Tokens", wallet.tokens)}
          ${figure("Winning", percent(wallet.winning))}${figure("Usual first buy", wallet.delay == null ? "?" : `after ${lasting(wallet.delay)}`)}${figure("Usually holds", lasting(wallet.hold))}</dl>
        <div class="links">${followButton(address)}${outside(`https://solscan.io/account/${address}`, "Solscan")}${copyButton(address)}</div></div>
      <h2>Profit over time</h2>${totalChart(wallet.curve, main.clientWidth - 80, 200, value => sol(value))}
      <div class="parts"><section class="wide"><h2>Its trades</h2><div class="table"><table><thead><tr><th>Token</th><th>When</th><th>First buy</th><th>Held</th><th>Put in</th><th>Got back</th><th>Result</th></tr></thead>
        <tbody>${wallet.rows.map(row => html`<tr data-go="token/${row.mint}"><td><a href="#token/${row.mint}">${row.symbol ?? short(row.mint)}</a></td><td>${ago(row.at)}</td>
          <td>${row.delay == null ? "?" : `after ${lasting(Math.max(row.delay, 0))}`}</td><td>${row.hold == null ? "-" : lasting(row.hold)}</td><td>${row.spent.toFixed(2)} SOL</td>
          <td>${row.received ? `${row.received.toFixed(2)} SOL` : html`<span class="muted">nothing yet</span>`}</td><td class="${row.received > row.spent && "up"}">${sol(row.received - row.spent)} SOL</td></tr>`)}</tbody></table></div>
        <p class="note-line muted">Tokens it still holds count as a loss, because nothing came back yet.</p></section></div></article>`;
  };
  get("wallet", { address }).then(
    found => {
      wallet = found;
      if (!closed) draw();
    },
    error => {
      if (!closed) {
        main.innerHTML = html`${message("Nothing recorded for this wallet", `${error.message} You can still follow it: its next trades will show up on the Live page.`)}
          <div class="tools">${followButton(address)}</div>`;
      }
    },
  );
  addEventListener("resize", draw);
  return {
    close() {
      closed = true;
      removeEventListener("resize", draw);
    },
  };
}
