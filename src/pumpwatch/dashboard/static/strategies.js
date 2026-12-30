// Try a strategy on the recorded tokens, compare several, and see what thousands of others gave.

import { add, draw, EXAMPLES, fromSearch, inWords, isForm, read, remove, START, toRule } from "./builder.js";
import { totalChart } from "./chart.js";
import {
  change, figure, get, html, lasting, loading, message, percent, precise, remember, saleName, shared, sol, whole,
} from "./tools.js";

const LEVELS = ["", "-75%", "-50%", "-25%", "0%", "+25%", "+50%", "+100%"];
const ORDERS = { trades: "Latest", best: "Best", worst: "Worst" };
const MOST_KEPT = 20;

const saved = remember("strategy");
let form = isForm(saved) ? { ...START, ...saved } : START;
let kept = [remember("strategies") ?? []].flat().filter(isForm);
let order = "trades";

const same = (a, b) => JSON.stringify(toRule(a)) === JSON.stringify(toRule(b));

export function showStrategies(main) {
  main.innerHTML = html`<div class="tools examples"><span class="muted">Start from</span>
      ${Object.keys(EXAMPLES).map(name => html`<button class="button" data-example="${name}">${name}</button>`)}</div>
    <div class="lab"><form></form><section class="answer" aria-live="polite">${loading()}</section></div>
    <section class="rules" id="kept" hidden></section>
    <section class="rules"><h2>Best rules on your data</h2><div id="rules">${loading()}</div></section>`;
  const element = main.querySelector("form");
  const answer = main.querySelector(".answer");
  const comparison = main.querySelector("#kept");
  const search = main.querySelector("#rules");
  const results = new Map(); // of the strategies kept to compare
  let last = null;
  let timer = null;
  let turn = 0;
  let closed = false;

  async function run() {
    const mine = ++turn;
    answer.classList.add("old");
    let show;
    const wrong = element.querySelector("input:invalid");
    if (wrong) {
      last = null;
      show = () => message("Check the form", `${wrong.ariaLabel}: ${wrong.validationMessage}`);
    } else {
      try {
        const result = await get("rule", toRule(form));
        if (mine === turn) last = result;
        show = () => describe(result, answer.clientWidth);
      } catch (error) {
        show = () => message("Nothing to test yet", error.message);
      }
    }
    if (closed || mine !== turn) return;
    answer.innerHTML = show();
    answer.classList.remove("old");
    markKept();
  }

  function update(next, redraw = true) {
    form = next;
    remember("strategy", form);
    if (redraw) element.innerHTML = draw(form);
    clearTimeout(timer);
    timer = setTimeout(run, 200);
  }

  function open(next) {
    update(next);
    main.scrollIntoView({ behavior: "smooth" });
  }

  element.addEventListener("input", event => {
    // The lists show or hide other fields
    update(read(element, form), event.target.matches("select"));
    if (event.target.matches("select")) element.querySelector(`[name="${event.target.name}"]`)?.focus();
  });
  element.addEventListener("submit", event => event.preventDefault());
  element.addEventListener("click", event => {
    const button = event.target.closest("button");
    if (!button) return;
    const { list, add: kind, remove: at } = button.dataset;
    form = read(element, form);
    update(kind ? add(form, list, kind) : remove(form, list, Number(at)));
    const pieces = element.querySelectorAll(`.piece[data-list="${list}"]`);
    const next = kind ? pieces[pieces.length - 1].querySelector("input, .remove") : element.querySelector(`.add[data-list="${list}"]`);
    next?.focus();
  });
  main.querySelector(".examples").addEventListener("click", event => {
    const name = event.target.dataset.example;
    if (name) update(EXAMPLES[name]);
  });

  // Strategies kept to compare

  function markKept() {
    const button = answer.querySelector(".keep");
    if (!button) return;
    button.disabled = kept.some(one => same(one, form)) || kept.length >= MOST_KEPT;
    button.textContent = button.disabled ? (kept.length >= MOST_KEPT ? "The list is full" : "Kept below") : "Keep to compare";
  }

  function drawKept() {
    comparison.hidden = !kept.length;
    comparison.innerHTML = kept.length ? compare(kept, results) : "";
    markKept();
  }

  async function fillKept() {
    for (const one of kept) {
      if (results.has(one)) continue;
      try {
        results.set(one, await get("rule", toRule(one)));
      } catch {
        return; // the message is already shown above
      }
      if (closed) return;
      drawKept();
    }
  }

  answer.addEventListener("click", event => {
    if (event.target.closest(".keep") && last) {
      const one = structuredClone(form);
      kept = [...kept, one];
      results.set(one, last);
      remember("strategies", kept);
      drawKept();
    }
    const wanted = event.target.closest("[data-order]")?.dataset.order;
    if (wanted && last) {
      order = wanted;
      answer.querySelector("#trades").innerHTML = trades(last);
      answer.querySelector(`[data-order="${wanted}"]`).focus();
    }
  });
  comparison.addEventListener("click", event => {
    const row = event.target.closest("tr[data-kept]");
    if (!row) return;
    const one = kept[row.dataset.kept];
    if (event.target.closest(".remove")) {
      kept = kept.filter(other => other !== one);
      remember("strategies", kept);
      drawKept();
    } else open(one);
  });

  // The big search

  let steady = false;
  let found = null;
  async function best() {
    let content;
    try {
      found = await get("rules", { steady: steady ? 1 : 0 });
      content = list(found, steady);
    } catch (error) {
      content = html`<p class="muted">${error.message}</p>`;
    }
    if (!closed) search.innerHTML = content;
  }
  search.addEventListener("change", event => {
    steady = event.target.checked;
    best();
  });
  search.addEventListener("click", event => {
    const row = event.target.closest(".pick");
    if (row) open(fromSearch(found.rules[row.dataset.rule]));
  });

  element.innerHTML = draw(form);
  drawKept();
  run().then(fillKept);
  best();
  return {
    close() {
      closed = true;
      clearTimeout(timer);
    },
  };
}

function describe(result, width) {
  if (!result.tokens) {
    return message("No token fits", `None of the ${whole(result.recorded)} recorded tokens passes these conditions. Loosen them a little.`);
  }
  const { average, first_half: first, second_half: second } = result;
  const wide = width >= 900; // same limit and same shares as in the styles
  const [left, right] = wide ? [((width - 56) * 1.3) / 2.3, (width - 56) / 2.3] : [width, width];
  const opposite = first != null && first > 0 !== second > 0;
  return html`<div class="result"><div><p class="muted">Average result of a trade</p>
      <p class="big ${average > 0 && "up"}">${precise(average)}</p></div><button class="button keep">Keep to compare</button></div>
    <dl class="figures">
      ${figure("Trades", whole(result.tokens))}
      ${figure("Winning", percent(result.winning))}
      ${result.average_win != null && figure("When it wins", precise(result.average_win))}
      ${result.average_loss != null && figure("When it loses", precise(result.average_loss))}
      ${figure("Median trade", precise(result.median))}
      ${first != null && figure("First half", precise(first))}
      ${figure("Second half", precise(second))}
    </dl>
    <p class="note-line muted">${opposite && "The two halves of the data disagree, so luck plays a big part here. "}Tested on ${whole(result.recorded)} recorded tokens.</p>
    <div class="halves">
      <section><h2>With 1 SOL in each trade</h2>${totalChart(result.curve, left, 190, value => `${sol(value)} SOL`)}</section>
      <section><h2>How the trades end</h2>${levels(result.levels, right)}</section>
      <section id="trades">${trades(result)}</section>
      <section><h2>Why it sold</h2>${reasons(result)}</section>
    </div>`;
}

function trades(result) {
  const shown = result[order];
  shared.trades = new Map(shown.map(trade => [trade.mint, trade])); // the token page draws them
  return html`<div class="pair"><h2>Trades</h2><div class="choice">${Object.entries(ORDERS).map(([name, text]) =>
      html`<button data-order="${name}" aria-pressed="${name === order}">${text}</button>`)}</div></div>
    <div class="table"><table><thead><tr><th>Token</th><th>Bought</th><th class="left">Sold</th><th>Result</th></tr></thead>
    <tbody>${shown.map(trade => html`<tr data-go="token/${trade.mint}"><td><a href="#token/${trade.mint}">${trade.symbol || "no name"}</a></td>
      <td>after ${lasting(trade.bought_at)}</td><td class="left wrap">${soldInWords(trade.sales)}</td>
      <td class="${trade.profit > 0 && "up"}">${precise(trade.profit)}</td></tr>`)}</tbody></table></div>`;
}

function soldInWords(sales) {
  if (sales.length > 1) return sales.map(sale => `${percent(sale.share)} ${saleName(sale)}`).join(", ");
  const [sale] = sales;
  return `${saleName(sale)}${sale.held == null ? "" : `, ${lasting(sale.held)} later`}`;
}

const WHY = {
  gain: "Take profit",
  "stop loss": "Stop loss",
  "trailing stop": "Trailing stop",
  "break even": "Break-even stop",
  "creator sold": "The creator sold",
  "too slow": "Too slow",
  time: "Time limit",
  end: "Kept until the end",
};

const reasons = result => html`<div class="table"><table><thead><tr><th>Reason</th><th>Trades</th><th>Sold</th><th>Price</th></tr></thead>
  <tbody>${[...result.reasons].sort((a, b) => b.sold - a.sold).map(({ reason, trades, sold, price }) =>
    html`<tr><td>${WHY[reason.replace(/ \d+$/, "")]}</td><td>${whole(trades)}</td><td>${sold < 0.01 ? "under 1%" : percent(sold)}</td><td>${change(price)}</td></tr>`)}</tbody></table></div>
  <p class="note-line muted">Price compared to the one you bought at, before slippage and fees.</p>`;

function compare(strategies, results) {
  const value = (result, name, write) => (result ? (result.tokens && result[name] != null ? write(result[name]) : "-") : "...");
  return html`<h2>Your strategies</h2><div class="table"><table><thead><tr><th>Buy</th><th class="left">Only if</th><th class="left">Sell</th><th>Trades</th><th>Winning</th><th>First half</th><th>Second half</th><th>Average</th><th></th></tr></thead>
    <tbody>${strategies.map((one, i) => {
      const { buy, only, sell } = inWords(one);
      const result = results.get(one);
      return html`<tr class="pick" data-kept="${i}"><td class="wrap"><button class="link">${buy}</button></td><td class="left wrap">${only}</td><td class="left wrap">${sell}</td>
        <td>${result ? whole(result.tokens) : "..."}</td><td>${value(result, "winning", percent)}</td><td>${value(result, "first_half", precise)}</td><td>${value(result, "second_half", precise)}</td>
        <td class="${result?.average > 0 && "up"}">${value(result, "average", precise)}</td>
        <td><button class="remove" aria-label="Remove this strategy"><svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M1,1L11,11M11,1L1,11"/></svg></button></td></tr>`;
    })}</tbody></table></div>`;
}

function levels(counts, width) {
  const size = 190;
  const step = width / counts.length;
  const most = Math.max(...counts);
  return html`<svg class="chart" width="${width}" height="${size}" role="img" aria-label="Number of trades by result">
    <path class="axis" d="M0,${size - 26}H${width}"/>
    ${counts.map((count, i) => {
      const tall = (count / most) * (size - 58);
      return html`<rect class="level ${i > 3 && "up"}" x="${i * step + 1}" y="${size - 26 - tall}" width="${step - 3}" height="${tall}"/>
        <text class="${count && "strong"}" x="${(i + 0.5) * step}" y="${size - 33 - tall}" text-anchor="middle">${count}</text>
        <text x="${i * step}" y="${size - 6}" text-anchor="middle">${LEVELS[i]}</text>`;
    })}</svg>`;
}

const FILTER_NAMES = {
  any: "any token",
  "creator wins 50%+": "creator wins half of the time",
  "first launch": "first token of its creator",
  "creator still holds": "creator has not sold",
  "8+ buyers": "8 buyers or more",
  "2x more bought than sold": "twice more bought than sold",
};

function list(found, steady) {
  const range = rule => {
    if (!rule.price_from) return rule.price_to ? `below ${change(rule.price_to)}` : "any";
    return rule.price_to ? `${change(rule.price_from)} to ${change(rule.price_to)}` : `above ${change(rule.price_from)}`;
  };
  return html`<div class="tools"><p class="muted">${whole(found.tried)} rules tried on ${whole(found.tokens)} recorded tokens, each with at least ${found.min_tokens} trades. Click one to open it above. The two halves are the start and the end of the recording.</p>
      <label class="end"><input type="checkbox" ${steady && "checked"}> Only those that work on both halves</label></div>
    ${found.rules.length ? html`<div class="table"><table><thead><tr><th>Buy</th><th class="left">Only</th><th>Price since launch</th><th>Take profit</th><th>Stop loss</th><th>Trailing</th><th>Sell after</th><th>Trades</th><th>Winning</th><th>First half</th><th>Second half</th><th>Average</th></tr></thead>
      <tbody>${found.rules.slice(0, 40).map((rule, i) => html`<tr class="pick" data-rule="${i}"><td><button class="link">${rule.entry_s ? `after ${lasting(rule.entry_s)}` : "at launch"}</button></td>
        <td class="left">${FILTER_NAMES[rule.filter]}</td><td>${range(rule)}</td>
        <td>${rule.take_profit ? change(rule.take_profit) : "-"}</td><td>${rule.stop_loss ? change(rule.stop_loss) : "-"}</td><td>${rule.trailing ? change(1 - rule.trailing) : "-"}</td><td>${rule.hold_s ? lasting(rule.hold_s) : "-"}</td>
        <td>${rule.tokens}</td><td>${percent(rule.winning)}</td><td>${precise(rule.first_half)}</td><td>${precise(rule.second_half)}</td>
        <td class="${rule.average > 0 && "up"}">${precise(rule.average)}</td></tr>`)}</tbody></table></div>`
      : html`<p class="muted">${found.tried ? "None for now. More data will tell." : "Not enough tokens yet. Let it record for an hour or two."}</p>`}`;
}
