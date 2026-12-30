// The form of the Strategies page: when to buy, on which conditions, and when to sell.

import { html, lasting } from "./tools.js";

const STARTS = { launch: "After the launch, wait", spotted: "When it shows up on Live" };
const WAITS = {
  "": "then buy right away",
  ready: "then buy once the conditions are met",
  dip: "then wait for a fall from its top of",
  rebound: "then wait for a rebound from its low of",
  rise: "then wait for a rise of",
};
const PARTS = { part: "a part", stake: "my stake" };

// Each piece has a name, the values it starts with, and the fields to change them
const CONDITIONS = {
  price: ["Price since launch", { from: "-15", to: "50" }, () => ["from", field("from", "%", -100, 1e6, false), "to", field("to", "%", -99, 1e6, false)]],
  buyers: ["Buyers", { n: "15" }, () => ["at least", field("n", "", 1, 1e5)]],
  holders: ["Still holding", { n: "10" }, () => ["at least", field("n", "", 1, 1e5)]],
  bought: ["SOL bought", { n: "5" }, () => ["at least", field("n", "SOL", 0, 1e5)]],
  ratio: ["More bought than sold", { n: "2" }, () => ["at least", field("n", "times", 0, 1e4)]],
  bundle: ["Bought at launch", { n: "15" }, () => ["by others, at most", field("n", "%", 0, 100)]],
  creator_holds: ["Creator has not sold", {}],
  winrate: ["Creator's wins", { n: "50" }, () => ["at least", field("n", "%", 1, 100)]],
  first_launch: ["Creator's first token", {}],
  no_spam: ["Not a spammer", {}],
};
const SALES = {
  gain: ["Take profit", { at: "100", what: "part", part: "50" }, piece => ["at", field("at", "%", 1, 1e6), "sell", choice("what", PARTS, "What to sell"), piece.what === "part" && field("part", "%", 1, 100)]],
  loss: ["Stop loss", { n: "50" }, () => ["at a loss of", field("n", "%", 1, 99)]],
  trailing: ["Trailing stop", { n: "35", from: "0" }, () => ["after a fall from the top of", field("n", "%", 1, 99), "once the gain reached", field("from", "%", 0, 1e6)]],
  break_even: ["Break-even stop", {}, () => ["at the buying price, after a take profit"]],
  hold: ["Time limit", { n: "300" }, () => ["sell after", field("n", "s", 1, 7200)]],
  slow: ["Too slow", { n: "20", after: "60" }, () => ["if it is not up", field("n", "%", -99, 1e6), "after", field("after", "s", 1, 7200)]],
  creator_sells: ["Creator sells", {}, () => ["sell right after"]],
};
const LISTS = { only: CONDITIONS, sell: SALES };
const LABELS = { n: "", from: "from", to: "to", at: "gain", part: "part to sell", after: "time" };

const piece = (kind, values = {}) => ({ kind, ...values });
const COSTS = { more: "10", less: "15" };
const BLANK = { start: "launch", after: "60", wait: "", move: "30", within: "300", only: [], sell: [], ...COSTS };

export const EXAMPLES = {
  "Stake back, then ride": {
    ...BLANK,
    only: [piece("buyers", { n: "15" }), piece("creator_holds")],
    sell: [piece("gain", { at: "100", what: "stake", part: "50" }), piece("trailing", { n: "40", from: "100" }), piece("loss", { n: "50" })],
  },
  "Three take profits": {
    ...BLANK,
    after: "30",
    only: [piece("buyers", { n: "8" })],
    sell: [
      piece("gain", { at: "50", what: "part", part: "40" }),
      piece("gain", { at: "150", what: "part", part: "30" }),
      piece("gain", { at: "400", what: "part", part: "30" }),
      piece("break_even"),
      piece("loss", { n: "40" }),
    ],
  },
  "Quick flip": {
    ...BLANK,
    after: "15",
    only: [piece("buyers", { n: "8" }), piece("ratio", { n: "2" })],
    sell: [piece("gain", { at: "60", what: "part", part: "100" }), piece("slow", { n: "20", after: "45" }), piece("loss", { n: "30" })],
  },
  "Buy the dip": {
    ...BLANK,
    start: "spotted",
    wait: "dip",
    move: "35",
    only: [piece("creator_holds")],
    sell: [piece("gain", { at: "50", what: "part", part: "50" }), piece("trailing", { n: "35", from: "50" }), piece("loss", { n: "40" })],
  },
  "Follow the crowd": {
    ...BLANK,
    after: "15",
    wait: "ready",
    only: [piece("buyers", { n: "40" }), piece("holders", { n: "20" }), piece("bundle", { n: "15" })],
    sell: [piece("trailing", { n: "35", from: "0" })],
  },
  "Leave with the creator": {
    ...BLANK,
    after: "15",
    only: [piece("creator_holds"), piece("buyers", { n: "8" })],
    sell: [piece("creator_sells"), piece("loss", { n: "50" })],
  },
};
export const START = EXAMPLES["Stake back, then ride"];

// Drawing. The fields read their value from the part of the form being drawn.

let values = null;

function field(name, unit, min, max, required = true) {
  const label = `${values.title}${LABELS[name] && ", "}${LABELS[name] ?? ""}`;
  return html`<span class="unit" data-unit="${unit}"><input type="number" name="${name}" step="any" min="${min}" max="${max}"
    value="${values[name]}" ${required && "required"} placeholder="any" aria-label="${label}"></span>`;
}

const choice = (name, options, label) => html`<select name="${name}" aria-label="${label}">${Object.entries(options)
  .map(([value, text]) => html`<option value="${value}" ${values[name] === value && "selected"}>${text}</option>`)}</select>`;

const words = parts => parts.filter(Boolean).map(part => (typeof part === "string" ? html`<span>${part}</span>` : part));

function drawPiece(list, one, i) {
  const [title, , parts] = LISTS[list][one.kind];
  values = { ...one, title };
  return html`<div class="piece" role="group" aria-label="${title}" data-list="${list}" data-i="${i}"><b>${title}</b>
    <button type="button" class="remove" data-list="${list}" data-remove="${i}" aria-label="Remove: ${title}"><svg width="12" height="12" viewBox="0 0 12 12" aria-hidden="true"><path d="M1,1L11,11M11,1L1,11"/></svg></button>
    ${parts && html`<div class="words">${words(parts(one))}</div>`}</div>`;
}

function drawList(list, form) {
  const used = new Set(form[list].map(one => one.kind));
  const left = Object.keys(LISTS[list]).filter(kind =>
    kind === "gain" || (!used.has(kind) && (kind !== "break_even" || used.has("gain"))));
  return html`${form[list].map((one, i) => drawPiece(list, one, i))}
    <div class="adds">${left.map(kind => html`<button type="button" class="add" data-list="${list}" data-add="${kind}">${LISTS[list][kind][0]}</button>`)}</div>`;
}

export function draw(form) {
  const buy = () => {
    values = { ...form, title: "Buy" };
    const waits = ["dip", "rebound", "rise"].includes(form.wait);
    return html`<div class="piece" data-list="form"><div class="words">
      ${words([
        choice("start", STARTS, "Start"),
        form.start === "launch" && field("after", "s", 0, 600),
        choice("wait", WAITS, "Then buy"),
        waits && field("move", "%", 1, form.wait === "dip" ? 99 : 1e4),
        form.wait && "give up after",
        form.wait && field("within", "s", 1, 7200),
      ])}</div></div>`;
  };
  const costs = () => {
    values = { ...form, title: "Slippage" };
    return html`<div class="piece" data-list="form"><div class="words">
      ${words(["buying", field("more", "%", 0, 500), "selling", field("less", "%", 0, 99)])}</div></div>`;
  };
  return html`<section><h2>Buy</h2>${buy()}</section>
    <section><h2>Only if</h2>${drawList("only", form)}</section>
    <section><h2>Sell</h2>${drawList("sell", form)}<p class="muted">What is left is sold when the tracking ends.</p></section>
    <section><h2>Slippage</h2>${costs()}<p class="muted">Fees of 4% are always counted.</p></section>`;
}

// Put what was typed in the form
export function read(element, form) {
  const next = structuredClone(form);
  for (const box of element.querySelectorAll(".piece")) {
    const target = box.dataset.list === "form" ? next : next[box.dataset.list][box.dataset.i];
    for (const input of box.querySelectorAll("input, select")) target[input.name] = input.value;
  }
  return next;
}

export function add(form, list, kind) {
  const next = piece(kind, LISTS[list][kind][1]);
  const gains = form.sell.filter(one => one.kind === "gain").map(one => Number(one.at));
  if (kind === "gain" && gains.length) next.at = String(Math.max(...gains) * 2);
  return { ...form, [list]: [...form[list], next] };
}

export function remove(form, list, i) {
  const rest = form[list].filter((_, at) => at !== i);
  const gains = rest.some(one => one.kind === "gain");
  return { ...form, [list]: rest.filter(one => one.kind !== "break_even" || gains) };
}

// A form saved by another version could have unknown pieces
export const isForm = form =>
  Object.entries(LISTS).every(([list, kinds]) => Array.isArray(form?.[list]) && form[list].every(one => one?.kind in kinds));

// The form speaks in percents, the server in multiples and shares

const share = text => Number(text) / 100;
const multiple = text => (text === "" ? "" : 1 + Number(text) / 100);

export function toRule(form) {
  const rule = {
    start: form.start === "spotted" ? "spotted" : form.after,
    wait: form.wait,
    move: share(form.move),
    within: form.within,
    entry_cost: share(form.more),
    exit_cost: share(form.less),
  };
  const simple = { buyers: "min_buyers", holders: "min_holders", bought: "min_bought", ratio: "min_ratio" };
  const gains = [];
  for (const one of [...form.only, ...form.sell]) {
    if (one.kind in simple) rule[simple[one.kind]] = one.n;
    else if (one.kind === "price") Object.assign(rule, { price_from: multiple(one.from), price_to: multiple(one.to) });
    else if (one.kind === "bundle") rule.max_bundle = share(one.n);
    else if (one.kind === "winrate") rule.min_winrate = share(one.n);
    else if (one.kind === "gain") gains.push(`${multiple(one.at)}:${one.what === "stake" ? "stake" : share(one.part)}`);
    else if (one.kind === "loss") rule.stop_loss = 1 - share(one.n);
    else if (one.kind === "trailing") Object.assign(rule, { trailing: share(one.n), trailing_from: multiple(one.from) });
    else if (one.kind === "hold") rule.hold = one.n;
    else if (one.kind === "slow") Object.assign(rule, { slow_after: one.after, slow_gain: multiple(one.n) });
    else rule[one.kind] = 1;
  }
  if (gains.length) rule.gains = gains.join(",");
  return rule;
}

// The same in a few words, for the list of strategies

const signed = text => `${Number(text) < 0 ? "-" : "+"}${Math.abs(text)}%`;

const SHORT = {
  price: ({ from, to }) => (from === "" ? `price below ${signed(to || 0)}` : to === "" ? `price above ${signed(from)}` : `price ${signed(from)} to ${signed(to)}`),
  buyers: ({ n }) => `${n}+ buyers`,
  holders: ({ n }) => `${n}+ holding`,
  bought: ({ n }) => `${n}+ SOL bought`,
  ratio: ({ n }) => `${n}x more bought than sold`,
  bundle: ({ n }) => `up to ${n}% bought at launch`,
  creator_holds: () => "creator has not sold",
  winrate: ({ n }) => `creator wins ${n}%+`,
  first_launch: () => "first token of its creator",
  no_spam: () => "no spammer",
  gain: ({ at, what, part }) => `${what === "stake" ? "stake" : Number(part) >= 100 ? "all" : `${part}%`} at ${signed(at)}`,
  loss: ({ n }) => `stop at -${n}%`,
  trailing: ({ n, from }) => `trailing ${n}%${Number(from) ? ` from ${signed(from)}` : ""}`,
  break_even: () => "then break even",
  hold: ({ n }) => `${lasting(Number(n))} at most`,
  slow: ({ n, after }) => `out if below ${signed(n)} after ${lasting(Number(after))}`,
  creator_sells: () => "when the creator sells",
};

export function inWords(form) {
  const start = form.start === "spotted" ? "when spotted" : Number(form.after) ? `after ${lasting(Number(form.after))}` : "at the launch";
  const wait = { "": "", ready: ", once ready", dip: `, ${form.move}% below its top`, rebound: `, ${form.move}% above its low`, rise: `, up ${form.move}%` }[form.wait];
  const list = pieces => pieces.map(one => SHORT[one.kind](one)).join(", ");
  return { buy: start + wait, only: list(form.only) || "any token", sell: list(form.sell) || "at the end" };
}

// A rule of the big search, put in the form

const near = value => String(Math.round(value * 100) / 100);
const FILTERS = {
  any: [],
  "creator wins 50%+": [piece("winrate", { n: "50" })],
  "first launch": [piece("first_launch")],
  "creator still holds": [piece("creator_holds")],
  "8+ buyers": [piece("buyers", { n: "8" })],
  "2x more bought than sold": [piece("ratio", { n: "2" })],
};

export function fromSearch(rule) {
  const only = [...FILTERS[rule.filter]];
  const [low, high] = [rule.price_from, rule.price_to].map(price => (price ? near((price - 1) * 100) : ""));
  if (low || high) only.unshift(piece("price", { from: low, to: high }));
  const sell = [];
  if (rule.take_profit) sell.push(piece("gain", { at: near((rule.take_profit - 1) * 100), what: "part", part: "100" }));
  if (rule.stop_loss) sell.push(piece("loss", { n: near((1 - rule.stop_loss) * 100) }));
  if (rule.trailing) sell.push(piece("trailing", { n: near(rule.trailing * 100), from: "0" }));
  if (rule.hold_s) sell.push(piece("hold", { n: String(rule.hold_s) }));
  return { ...BLANK, after: String(rule.entry_s), only, sell, more: near(rule.entry_cost * 100), less: near(rule.exit_cost * 100) };
}
