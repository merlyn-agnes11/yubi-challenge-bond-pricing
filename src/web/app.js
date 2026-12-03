"use strict";

/* =====================================================================
   Bond Pricing Engine - browser client. No framework, no build step.
   Money and yields are handled as decimal STRINGS, never as floats:
   the browser sends exactly what the user typed and shows exactly what
   the API returned (rounded with BigInt, not Number).
   ===================================================================== */

const FREQUENCIES = [[1, "Annual"], [2, "Semi-annual"], [4, "Quarterly"], [12, "Monthly"]];
const DAY_COUNTS = ["30/360", "30E/360", "ACT/360", "ACT/365F", "ACT/ACT ISDA"];

/* ---------- exact decimal helpers (strings in, strings out) ---------- */

/** "6.5" (percent) -> "0.065" (fraction) by moving the decimal point, with no floating point. */
function pctToFraction(text) {
  const s = String(text).trim();
  if (!/^[+-]?(\d+\.?\d*|\.\d+)$/.test(s)) throw new Error("Enter a number such as 6.5");
  const sign = s.startsWith("-") ? "-" : "";
  const body = s.replace(/^[+-]/, "");
  let [int, frac = ""] = body.split(".");
  int = (int || "0").padStart(2, "0");
  const newInt = int.slice(0, -2).replace(/^0+(?=\d)/, "") || "0";
  return sign + newInt + "." + int.slice(-2) + frac;
}

/** "0.0825000000" (fraction) -> "8.250000%" for display. */
function fractionToPct(text) {
  const neg = text.startsWith("-");
  let [int, frac = ""] = text.replace(/^-/, "").split(".");
  frac = frac.padEnd(2, "0");
  const newInt = (int + frac.slice(0, 2)).replace(/^0+(?=\d)/, "");
  const out = roundDecimal(newInt + "." + frac.slice(2), 6);
  return (neg && !/^0\.0+$/.test(out) ? "-" : "") + out + "%";
}

/** Round a decimal string half-up to `places` digits using BigInt (exact). */
function roundDecimal(s, places) {
  const neg = s.startsWith("-");
  const t = neg ? s.slice(1) : s;
  let [int, frac = ""] = t.split(".");
  frac = frac.padEnd(places + 1, "0");
  let n = BigInt(int + frac.slice(0, places));
  if (frac.charCodeAt(places) - 48 >= 5) n += 1n;
  const digits = n.toString().padStart(places + 1, "0");
  const out = places === 0 ? digits : digits.slice(0, -places) + "." + digits.slice(-places);
  return (neg && n !== 0n ? "-" : "") + out;
}

/** 1234567.891 -> "1,234,567.891" (adds thousands separators to the integer part only). */
function group(s) {
  const neg = s.startsWith("-");
  const [int, frac] = s.replace(/^-/, "").split(".");
  const g = int.replace(/\B(?=(\d{3})+(?!\d))/g, ",");
  return (neg ? "-" : "") + g + (frac !== undefined ? "." + frac : "");
}

const money = (s, places = 6) => group(roundDecimal(s, places));

/* ---------- small DOM helpers ---------- */

function el(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v;
    else node.setAttribute(k, v);
  }
  for (const c of children) node.append(c);
  return node;
}

const today = () => new Date().toLocaleDateString("en-CA");   // YYYY-MM-DD in local time

function metric(label, value, hint = "") {
  const box = el("div", { class: "metric" });
  box.append(el("div", { class: "k" }, label), el("div", { class: "v" }, value));
  if (hint) box.append(el("div", { class: "h" }, hint));
  return box;
}

function banner(message) {
  return el("div", { class: "banner error", role: "alert" }, message);
}

/* ---------- API access ---------- */

function describeError(data, status) {
  if (data && typeof data.detail === "string") return data.detail;
  if (data && Array.isArray(data.detail)) {
    return data.detail.map(d => `${(d.loc || []).slice(1).join(".") || "input"}: ${d.msg}`).join("; ");
  }
  return `Request failed (HTTP ${status})`;
}

async function api(path, body) {
  let res;
  try {
    res = await fetch(path, body === undefined ? {} : {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });
  } catch (e) {
    throw new Error("Cannot reach the API. Is the server running?");
  }
  const data = await res.json().catch(() => null);
  if (!res.ok) throw new Error(describeError(data, res.status));
  return data;
}

/* ---------- shared bond form ---------- */

function bondFields() {
  const freq = FREQUENCIES.map(([v, n]) => `<option value="${v}"${v === 2 ? " selected" : ""}>${n}</option>`).join("");
  const dc = DAY_COUNTS.map(d => `<option>${d}</option>`).join("");
  return `
    <label>Face value<input name="face" inputmode="decimal" value="100" required></label>
    <label>Coupon rate (% per year)<input name="coupon" inputmode="decimal" value="6" required></label>
    <label>Maturity date<input name="maturity" type="date" value="2035-01-15" required></label>
    <label>Coupon frequency<select name="frequency">${freq}</select></label>
    <label>Day-count convention<select name="day_count">${dc}</select></label>
    <label>Settlement date<input name="settlement" type="date" value="${today()}" required></label>`;
}

function readBond(form) {
  const f = new FormData(form);
  const face = String(f.get("face")).trim();
  if (!/^\d+(\.\d+)?$/.test(face) || /^0+(\.0+)?$/.test(face)) throw new Error("Face value must be a positive number");
  return {
    bond: {
      face,
      coupon_rate: pctToFraction(f.get("coupon")),
      maturity: f.get("maturity"),
      frequency: Number(f.get("frequency")),
      day_count: f.get("day_count"),
    },
    settlement: f.get("settlement"),
    form: f,
  };
}

/** Wire a form so it shows a busy state, runs `work`, and renders either the result or an error. */
function wire(form, resultBox, work) {
  const button = form.querySelector("button[type=submit]");
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const label = button.textContent;
    button.disabled = true;
    button.textContent = "Calculating...";
    resultBox.replaceChildren();
    try {
      await work(resultBox);
    } catch (e) {
      resultBox.replaceChildren(banner(e.message));
    } finally {
      button.disabled = false;
      button.textContent = label;
    }
  });
}

function page(title, lead) {
  const view = document.getElementById("view");
  view.replaceChildren(el("h1", {}, title), el("p", { class: "lead" }, lead));
  return view;
}

function formCard(title, extraFields, buttonText) {
  const card = el("div", { class: "card" });
  card.append(el("h2", {}, title));
  const form = el("form", { novalidate: "" });
  form.innerHTML = `<div class="grid">${bondFields()}${extraFields}</div>
    <div class="actions"><button type="submit">${buttonText}</button></div>`;
  card.append(form);
  return { card, form };
}

/* ---------- pages ---------- */

function pricePage() {
  const view = page("Price a bond", "Enter the bond's terms and a market yield to get its dirty price, accrued interest and clean (quoted) price.");
  const { card, form } = formCard("Bond and market yield",
    `<label>Yield (% per year)<input name="yield" inputmode="decimal" value="8.25" required></label>`, "Calculate price");
  const out = el("div");
  view.append(card, out);
  wire(form, out, async (box) => {
    const { bond, settlement, form: f } = readBond(form);
    const r = await api("/api/price", { bond, settlement, yield: pctToFraction(f.get("yield")) });
    const grid = el("div", { class: "metrics" });
    grid.append(
      metric("Clean price", money(r.clean), "quoted price"),
      metric("Dirty price", money(r.dirty), "clean + accrued; what the buyer pays"),
      metric("Accrued interest", money(r.accrued), "interest earned since last coupon"));
    const result = el("div", { class: "card" }, el("h2", {}, "Result"), grid,
      el("p", { class: "note" }, "Computed by the reference engine in 50-digit decimal arithmetic, rounded half-up for display."));
    box.replaceChildren(result);
  });
}

function yieldPage() {
  const view = page("Solve yield", "Enter a market (clean) price and find the yield that reproduces it. The solver is Newton's method inside a bracket, so it always converges.");
  const { card, form } = formCard("Bond and market price",
    `<label>Clean price<input name="price" inputmode="decimal" value="86.12" required></label>`, "Solve yield");
  const out = el("div");
  view.append(card, out);
  wire(form, out, async (box) => {
    const { bond, settlement, form: f } = readBond(form);
    const price = String(f.get("price")).trim();
    if (!/^\d+(\.\d+)?$/.test(price)) throw new Error("Clean price must be a positive number");
    const r = await api("/api/yield", { bond, settlement, clean_price: price });
    const grid = el("div", { class: "metrics" });
    grid.append(
      metric("Yield", fractionToPct(r.yield), "annual, compounded at the coupon frequency"),
      metric("Iterations", String(r.iterations), "solver steps"),
      metric("Bisection steps", String(r.bisection_steps), "safeguard steps when Newton left the bracket"));
    box.replaceChildren(el("div", { class: "card" }, el("h2", {}, "Result"), grid));
  });
}

function riskPage() {
  const view = page("Risk measures", "How far does the price move when yields move? Duration, convexity, DV01 and yield elasticity, with the full price-yield curve.");
  const { card, form } = formCard("Bond and market yield",
    `<label>Yield (% per year)<input name="yield" inputmode="decimal" value="7" required></label>`, "Calculate risk");
  const out = el("div");
  view.append(card, out);
  wire(form, out, async (box) => {
    const { bond, settlement, form: f } = readBond(form);
    const yPct = String(f.get("yield")).trim();
    const r = await api("/api/risk", { bond, settlement, yield: pctToFraction(yPct) });
    const grid = el("div", { class: "metrics" });
    grid.append(
      metric("Modified duration", money(r.modified_duration, 4), "% price change per 1% yield (approx.)"),
      metric("Macaulay duration", money(r.macaulay_duration, 4), "years; PV-weighted average payment time"),
      metric("Convexity", money(r.convexity, 4), "curvature of the price-yield curve"),
      metric("DV01", money(r.dv01, 6), "price change for +1 basis point"),
      metric("Yield elasticity", money(r.yield_elasticity, 4), "% price change per 1% change in the yield level"),
      metric("Dirty price", money(r.dirty, 6)));
    const result = el("div", { class: "card" }, el("h2", {}, "Result"), grid);
    box.replaceChildren(result);
    try {
      result.append(await curveBlock(bond, settlement, yPct));
    } catch (e) {
      result.append(el("p", { class: "note" }, "Price-yield curve unavailable: " + e.message));
    }
  });
}

/** Price the bond at 25 yields around the chosen one (fast engine) and draw the curve. */
async function curveBlock(bond, settlement, yPct) {
  const centerBp = Math.round(parseFloat(yPct) * 100);        // only used to choose the grid, never for pricing
  const minBp = Math.ceil((-bond.frequency + 0.05) * 10000);   // stay above the yield floor of -f
  const bps = [];
  for (let i = -12; i <= 12; i++) { const b = centerBp + i * 25; if (b > minBp) bps.push(b); }
  const items = bps.map(b => ({ bond, settlement, yield: (b / 10000).toFixed(4) }));
  const res = await api("/api/batch/price", { engine: "fast", items });
  const pts = res.results.map((r, i) => ({ x: bps[i] / 100, y: parseFloat(r.dirty) }));
  const wrap = el("div");
  wrap.append(el("h2", { style: "margin-top:24px" }, "Price-yield curve (dirty price)"));
  wrap.insertAdjacentHTML("beforeend", curveSvg(pts, centerBp / 100));
  wrap.append(el("p", { class: "note" }, "Drawn from 25 prices computed by the fast engine. The bend is convexity."));
  return wrap;
}

function curveSvg(pts, centerX) {
  const W = 640, H = 260, L = 64, R = 20, T = 16, B = 38;
  const xs = pts.map(p => p.x), ys = pts.map(p => p.y);
  const x0 = Math.min(...xs), x1 = Math.max(...xs);
  let y0 = Math.min(...ys), y1 = Math.max(...ys);
  if (y0 === y1) { y0 -= 1; y1 += 1; }
  const sx = x => L + (x - x0) / ((x1 - x0) || 1) * (W - L - R);
  const sy = y => T + (1 - (y - y0) / (y1 - y0)) * (H - T - B);
  let g = "";
  for (let i = 0; i <= 4; i++) {
    const yv = y0 + (y1 - y0) * i / 4, py = sy(yv);
    g += `<line class="grid-line" x1="${L}" x2="${W - R}" y1="${py}" y2="${py}"/><text x="${L - 8}" y="${py + 4}" text-anchor="end">${yv.toFixed(1)}</text>`;
  }
  for (let i = 0; i <= 4; i++) {
    const xv = x0 + (x1 - x0) * i / 4, px = sx(xv);
    g += `<text x="${px}" y="${H - 14}" text-anchor="middle">${xv.toFixed(2)}%</text>`;
  }
  const path = pts.map((p, i) => `${i ? "L" : "M"}${sx(p.x).toFixed(1)},${sy(p.y).toFixed(1)}`).join(" ");
  const c = pts.reduce((a, p) => Math.abs(p.x - centerX) < Math.abs(a.x - centerX) ? p : a, pts[0]);
  return `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="Price versus yield curve">
    <line class="axis" x1="${L}" x2="${L}" y1="${T}" y2="${H - B}"/><line class="axis" x1="${L}" x2="${W - R}" y1="${H - B}" y2="${H - B}"/>
    ${g}<path class="curve" d="${path}"/>
    <circle class="pt" cx="${sx(c.x)}" cy="${sy(c.y)}" r="5"/>
    <text class="lbl" x="${Math.min(sx(c.x) + 10, W - 110)}" y="${sy(c.y) - 10}">${c.x.toFixed(2)}% : ${c.y.toFixed(3)}</text>
    <text x="${W / 2}" y="${H}" text-anchor="middle"> </text></svg>`;
}

function batchPage() {
  const view = page("Batch pricing", "Price many bonds in one request. Paste JSON or upload a file, in the same format as the command-line sample evaluation.");
  const card = el("div", { class: "card" });
  card.append(el("h2", {}, "Input"));
  const form = el("form", { novalidate: "" });
  form.innerHTML = `
    <textarea name="json" spellcheck="false" aria-label="Batch input JSON" placeholder='{"items": [ {"name": "My bond", "bond": {...}, "settlement": "2026-04-03", "yield": "0.06"} ]}'></textarea>
    <div class="actions">
      <label style="flex-direction:row;align-items:center;gap:8px">Engine
        <select name="engine"><option value="fast">fast (NumPy float64)</option><option value="reference">reference (50-digit decimal)</option></select></label>
      <button type="submit">Price batch</button>
      <button type="button" class="secondary" id="load-sample">Load sample bonds</button>
      <label class="secondary" style="flex-direction:row;gap:6px;align-items:center;cursor:pointer">
        <input type="file" id="file" accept=".json,application/json" style="max-width:220px"></label>
    </div>`;
  card.append(form);
  const out = el("div");
  view.append(card, out);

  form.querySelector("#load-sample").addEventListener("click", async () => {
    try {
      const sample = await api("/api/sample");
      form.json.value = JSON.stringify({ items: sample.items }, null, 2);
      out.replaceChildren();
    } catch (e) { out.replaceChildren(banner(e.message)); }
  });
  form.querySelector("#file").addEventListener("change", async (event) => {
    const file = event.target.files[0];
    if (file) { form.json.value = await file.text(); out.replaceChildren(); }
  });

  wire(form, out, async (box) => {
    let parsed;
    try { parsed = JSON.parse(form.json.value); } catch (e) { throw new Error("The input is not valid JSON: " + e.message); }
    const rows = Array.isArray(parsed) ? parsed : parsed.items;
    if (!Array.isArray(rows) || rows.length === 0) throw new Error('Provide a non-empty list under "items".');
    const names = rows.map((r, i) => (r && r.name) || `Bond ${i + 1}`);
    const items = rows.map(r => { const { name, ...rest } = r || {}; return rest; });   // the API does not accept "name"
    const engine = form.engine.value;
    const t0 = performance.now();
    const res = await api("/api/batch/price", { engine, items });
    const ms = performance.now() - t0;

    const chips = el("div", { class: "chips" });
    for (const t of [`${res.count} bonds`, `${res.engine} engine`, `${ms.toFixed(0)} ms round trip`]) chips.append(el("span", { class: "chip" }, t));
    const tbody = el("tbody");
    res.results.forEach((r, i) => {
      const tr = el("tr");
      tr.append(el("td", {}, names[i]), el("td", { class: "num" }, money(r.clean)), el("td", { class: "num" }, money(r.dirty)), el("td", { class: "num" }, money(r.accrued)));
      tbody.append(tr);
    });
    const table = el("table");
    table.append(el("thead", {}, el("tr", {}, el("th", {}, "Bond"), el("th", { class: "num" }, "Clean"), el("th", { class: "num" }, "Dirty"), el("th", { class: "num" }, "Accrued"))), tbody);
    const csv = el("button", { type: "button", class: "secondary" }, "Download CSV");
    csv.addEventListener("click", () => downloadCsv(names, res.results));
    box.replaceChildren(el("div", { class: "card" }, el("h2", {}, "Results"), chips, el("div", { class: "table-wrap" }, table), el("div", { class: "actions" }, csv)));
  });
}

function downloadCsv(names, results) {
  const q = s => `"${String(s).replace(/"/g, '""')}"`;
  const lines = ["bond,clean,dirty,accrued", ...results.map((r, i) => [q(names[i]), r.clean, r.dirty, r.accrued].join(","))];
  const url = URL.createObjectURL(new Blob([lines.join("\n")], { type: "text/csv" }));
  const a = el("a", { href: url, download: "bond-prices.csv" });
  document.body.append(a); a.click(); a.remove(); URL.revokeObjectURL(url);
}

async function historyPage() {
  const view = page("Run history", "Every successful pricing call is stored in the database as an audit trail. Failed requests are not recorded.");
  const card = el("div", { class: "card" }, el("h2", {}, "Latest runs"));
  view.append(card);
  card.append(el("p", { class: "note" }, "Loading..."));
  try {
    const { runs } = await api("/api/runs?limit=50");
    if (runs.length === 0) { card.replaceChildren(el("h2", {}, "Latest runs"), el("div", { class: "empty" }, "No runs yet. Price a bond and it will appear here.")); return; }
    const tbody = el("tbody");
    for (const r of runs) {
      const tr = el("tr");
      tr.append(el("td", {}, String(r.id)), el("td", {}, new Date(r.created_at).toLocaleString()), el("td", {}, r.endpoint),
        el("td", {}, r.engine), el("td", { class: "num" }, String(r.item_count)), el("td", { class: "num" }, r.duration_ms.toFixed(2)));
      tbody.append(tr);
    }
    const table = el("table");
    table.append(el("thead", {}, el("tr", {}, ...["#", "Time", "Endpoint", "Engine"].map(h => el("th", {}, h)), el("th", { class: "num" }, "Items"), el("th", { class: "num" }, "Duration (ms)"))), tbody);
    card.replaceChildren(el("h2", {}, "Latest runs"), el("div", { class: "table-wrap" }, table));
  } catch (e) { card.replaceChildren(el("h2", {}, "Latest runs"), banner(e.message)); }
}

/* ---------- routing and startup ---------- */

const ROUTES = { price: pricePage, yield: yieldPage, risk: riskPage, batch: batchPage, history: historyPage };

function render() {
  const route = (location.hash.replace(/^#\//, "") || "price");
  const fn = ROUTES[route] || ROUTES.price;
  document.querySelectorAll("#nav a").forEach(a => a.classList.toggle("active", a.dataset.route === (ROUTES[route] ? route : "price")));
  fn();
  document.title = document.querySelector("h1").textContent + " - Bond Pricing Engine";
}

async function checkHealth() {
  const box = document.getElementById("health");
  try {
    const h = await api("/api/health");
    box.replaceChildren(el("span", { class: "dot on" }), el("span", {}, `API online - ${h.stored_runs} runs stored`));
  } catch (e) {
    box.replaceChildren(el("span", { class: "dot off" }), el("span", {}, "API offline"));
  }
}

window.addEventListener("hashchange", () => { render(); checkHealth(); });
render();
checkHealth();