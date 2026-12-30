// The track record of everyone who launched a token.

import {
  ago, change, copyButton, figure, find, followButton, get, html, lasting, loading, message, outside, percent,
  remember, short, tone, whole,
} from "./tools.js";

const SORTS = {
  wins: ["Most wins", row => row.wins * 1000 + row.winrate],
  winrate: ["Best win rate", row => row.winrate * 1000 + row.judged],
  launches: ["Most launches", row => row.launches],
  rugs: ["Most rugs", row => row.rugs],
};
const GROUPS = {
  everyone: "Everyone",
  "first launch": "First token",
  "2+ launches": "Launched 2 or more",
  "2+ launches, at least one win": "Already had a win",
  "2+ launches, 50% wins": "Wins half of the time",
};
const choice = { minimum: 3, sort: "wins", ...remember("creators") };

export function showCreators(main) {
  main.innerHTML = html`<section class="intro"><h2>Does the past of the creator help?</h2><div id="groups"></div></section>
    <form class="tools">
      <input type="search" id="search" placeholder="Address of a creator" aria-label="Address of a creator">
      <label>At least <input type="number" id="minimum" min="1" max="1000" value="${choice.minimum}"> launches</label>
      <select id="sort" class="end" aria-label="Sort">${Object.entries(SORTS).map(([value, [text]]) =>
        html`<option value="${value}" ${choice.sort === value && "selected"}>${text}</option>`)}</select>
    </form>
    <div id="list">${loading()}</div>`;
  let turn = 0;
  let found = null;
  let closed = false;

  async function load() {
    const mine = ++turn;
    try {
      const answer = await get("creators", { min_tokens: choice.minimum });
      if (closed || mine !== turn) return;
      found = answer;
      draw();
    } catch (error) {
      if (!closed && mine === turn) find("#list").innerHTML = message("No creator to show yet", error.message);
    }
  }
  function draw() {
    if (found) find("#list").innerHTML = list(found);
  }
  get("groups").then(
    ({ groups }) => {
      if (closed) return;
      find("#groups").innerHTML = groups.length
        ? html`<dl class="figures">${groups.filter(group => group.name in GROUPS).map(group =>
            figure(GROUPS[group.name], html`${percent(group.wins)} <small class="muted">of ${whole(group.tokens)}</small>`))}</dl>
          <p class="muted">Share of tokens that won: they graduated, or doubled thanks to real buyers.</p>`
        : html`<p class="muted">Not enough tokens to tell yet.</p>`;
    },
    error => !closed && (find("#groups").innerHTML = html`<p class="muted">${error.message}</p>`),
  );

  main.querySelector("form").addEventListener("submit", event => {
    event.preventDefault();
    const address = find("#search").value.trim();
    if (address) location.hash = `creator/${address}`;
  });
  find("#minimum").addEventListener("change", event => {
    choice.minimum = Math.max(1, Number(event.target.value) || 3);
    remember("creators", choice);
    load();
  });
  find("#sort").addEventListener("change", event => {
    choice.sort = event.target.value;
    remember("creators", choice);
    draw();
  });
  load();
  return { close: () => (closed = true) };
}

// One bar per token, as high as its best price
function strip(bars) {
  const tall = mult => Math.max(3, Math.min(Math.log2(Math.max(mult, 1)) * 12, 38));
  return html`<svg width="${bars.length * 11}" height="50" aria-hidden="true">${bars.map(([mult, win], i) =>
    html`<rect class="bar ${win && "up"}" x="${i * 11}" y="${44 - tall(mult)}" width="8" height="${tall(mult)}"/>`)}</svg>`;
}

function list(found) {
  const order = SORTS[choice.sort][1];
  const rows = [...found.rows].sort((a, b) => order(b) - order(a));
  const note = html`<p class="note">${whole(found.creators)} creators known, ${whole(found.shown)} with ${choice.minimum} launches or more. One bar per token, as high as its best price. Colored when it won.</p>`;
  if (!rows.length) return html`${note}${message("No creator matches", "Lower the number of launches, or record for longer.")}`;
  return html`${note}<div class="lanes makers"><div class="head"><span>Creator</span><span>Tokens</span><span>Launches</span><span>Wins</span><span>Win rate</span><span>Graduated</span><span>Rugs</span></div>
    ${rows.map(row => html`<article class="lane"><a class="open" href="#creator/${row.address}"><b>${short(row.address)}</b></a>
      <div class="track-cell">${strip(row.bars)}</div><span class="number muted">${row.launches}</span><span class="number">${row.wins}</span>
      <span class="number ${row.winrate >= 0.5 && "up"}">${percent(row.winrate)}</span><span class="number muted">${row.migrated || "-"}</span><span class="number ${row.rugs ? "warn" : "muted"}">${row.rugs || "-"}</span></article>`)}</div>`;
}

export function showCreator(main, address) {
  let closed = false;
  main.innerHTML = loading();
  get("creator", { address }).then(
    found => {
      if (closed) return;
      main.innerHTML = html`<article class="sheet"><a class="muted" href="#creators">All creators</a>
        <div class="title"><div><h1>${short(address)}</h1><p>Creator of ${whole(found.launches)} ${found.launches === 1 ? "token" : "tokens"} since the start of the recording</p></div>
          <dl class="figures">${figure("Wins", found.wins)}${figure("Win rate", percent(found.winrate), found.winrate >= 0.5 ? "up" : "")}
            ${figure("Graduated", found.migrated)}${figure("Rugs", found.rugs, found.rugs ? "warn" : "")}</dl>
          <div class="links">${followButton(address)}${outside(`https://solscan.io/account/${address}`, "Solscan")}${copyButton(address)}</div></div>
        <div class="table"><table><thead><tr><th>Token</th><th>Launched</th><th>Its first buy</th><th>Best price</th><th>Reached after</th><th>End price</th><th class="left">Result</th></tr></thead>
          <tbody>${found.rows.map(row => html`<tr data-go="token/${row.mint}"><td><a href="#token/${row.mint}">${row.symbol || "no name"}</a></td><td>${ago(row.at)}</td>
            <td>${row.first_buy == null ? "?" : `${row.first_buy.toFixed(2)} SOL`}</td>
            ${row.best == null ? html`<td colspan="3" class="muted">launched less than 15 minutes ago</td><td></td>` : html`<td class="${tone(row.best) === "up" && "up"}">${change(row.best)}</td><td>${row.peak_s ? lasting(row.peak_s) : "-"}</td><td>${change(row.final)}</td>
              <td class="left">${row.migrated ? "graduated" : row.win ? "win" : html`<span class="muted">${row.open ? "still moving" : "no win"}</span>`}</td>`}</tr>`)}</tbody></table></div>
        <p class="note-line muted">Prices are compared to the launch.</p></article>`;
    },
    error => !closed && (main.innerHTML = message("Nothing recorded for this creator", error.message)),
  );
  return { close: () => (closed = true) };
}
