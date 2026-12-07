"use strict";

const $ = (s) => document.querySelector(s);
const form = $("#controls");
const charts = {};
let last = { run: null, conv: null, scale: null };
let options = null;

// Fixed colour per entity (never by rank).
const SERIES = { lindblad: "--series-1", ideal: "--series-2", hardware: "--series-3" };
const STRATEGY_SLOT = { reset: "--series-1", naive: "--series-2", mine: "--series-3" };

const css = (name) => getComputedStyle($(".viz-root")).getPropertyValue(name).trim();
const fmt = (x, d = 4) => (x == null || Number.isNaN(x) ? "–" : Number(x).toFixed(d));

function bytes(n) {
  const u = ["B", "kB", "MB", "GB", "TB", "PB", "EB"];
  let i = 0;
  while (n >= 1000 && i < u.length - 1) { n /= 1000; i++; }
  return `${n < 10 ? n.toFixed(1) : Math.round(n)} ${u[i]}`;
}

// ------------------------------------------------------------ form
function readParams() {
  const f = new FormData(form);
  const params = {};
  for (const k of Object.keys(options.defaults)) params[k] = f.get(k);
  return {
    params,
    strategy: f.get("strategy"),
    backend: f.get("backend"),
    shots: f.get("shots"),
    max_points: f.get("max_points"),
    ibm_backend: f.get("ibm_backend"),
  };
}

function addOption(select, value, label, disabled = false) {
  const o = document.createElement("option");
  o.value = value;
  o.textContent = label;
  o.disabled = disabled;
  select.appendChild(o);
}

async function init() {
  options = await (await fetch("/api/options")).json();
  for (const [k, v] of Object.entries(options.defaults)) {
    const el = form.elements[k];
    if (el && el.tagName === "INPUT") el.value = v;
  }
  const st = form.elements.initial_state;
  for (const [k, v] of Object.entries(options.initial_states)) addOption(st, k, v);
  st.value = options.defaults.initial_state;
  const sg = form.elements.strategy;
  for (const s of options.strategies) addOption(sg, s.key, s.name + (s.implemented ? "" : " (not implemented)"), !s.implemented);
  const bk = form.elements.backend;
  for (const b of options.backends) addOption(bk, b.key, b.name);
  sg.addEventListener("change", describeStrategy);
  bk.addEventListener("change", toggleShotOpts);
  describeStrategy();
  toggleShotOpts();
  refreshJobs();
}

function describeStrategy() {
  const s = options.strategies.find((x) => x.key === form.elements.strategy.value);
  $("#strategy-desc").textContent = s ? s.description : "";
}
function toggleShotOpts() {
  $("#shot-opts").style.display = form.elements.backend.value === "ideal" ? "none" : "";
}

function setStatus(msg, kind = "") {
  const el = $("#status");
  el.className = `status ${kind}`;
  el.textContent = msg;
}

async function post(url, body) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
  const j = await r.json();
  if (!r.ok) throw new Error(j.error || r.statusText);
  return j;
}

form.addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const body = readParams();
  $("#run").disabled = true;
  $("#results").classList.add("loading");
  const t0 = performance.now();
  setStatus(body.backend === "ideal" ? "Running Lindblad solver and ideal circuit simulation…" : "Running… noisy-device tomography can take up to a minute.", "busy");
  try {
    const [run, conv, scale] = await Promise.all([
      post("/api/run", body),
      post("/api/convergence", body).catch((e) => ({ error: e.message })),
      post("/api/scaling", body).catch((e) => ({ error: e.message })),
    ]);
    last = { run, conv, scale };
    renderAll();
    setStatus(`Done in ${((performance.now() - t0) / 1000).toFixed(1)} s. Exact circuit simulation used Aer's ${run.ideal_method.replace(/_/g, " ")} method.`);
  } catch (e) {
    setStatus(e.message, "error");
  } finally {
    $("#run").disabled = false;
    $("#results").classList.remove("loading");
  }
});

// ------------------------------------------------------------ charts
function baseOptions({ xTitle, yTitle, yMin, yMax, logX = false, logY = false }) {
  const text = css("--text-secondary");
  const grid = css("--grid");
  return {
    responsive: true,
    maintainAspectRatio: false,
    animation: false,
    interaction: { mode: "x", intersect: false },
    plugins: {
      legend: { display: false },
      tooltip: {
        backgroundColor: css("--surface-1"),
        titleColor: css("--text-secondary"),
        bodyColor: css("--text-primary"),
        borderColor: css("--border"),
        borderWidth: 1,
        usePointStyle: true,
        callbacks: {
          title: (items) => (items.length ? `${xTitle} = ${fmt(items[0].parsed.x, 3)}` : ""),
          label: (it) => ` ${fmt(it.parsed.y, logY ? 6 : 4)}  ${it.dataset.label}`,
        },
      },
    },
    scales: {
      x: {
        type: logX ? "logarithmic" : "linear",
        title: { display: true, text: xTitle, color: text },
        ticks: { color: text },
        grid: { color: grid },
        border: { color: grid },
      },
      y: {
        type: logY ? "logarithmic" : "linear",
        min: yMin, max: yMax,
        title: { display: true, text: yTitle, color: text },
        ticks: { color: text },
        grid: { color: grid },
        border: { color: grid },
      },
    },
  };
}

function lineSet(label, xs, ys, colorVar, { points = false, line = true, dash = null, pointStyle = "circle" } = {}) {
  const c = css(colorVar);
  return {
    label,
    data: xs.map((x, i) => ({ x, y: ys[i] })),
    borderColor: c,
    backgroundColor: c,
    borderWidth: line ? 2 : 0,
    showLine: line,
    borderDash: dash || [],
    pointRadius: points ? 4 : 0,
    pointHoverRadius: points ? 6 : 3,
    pointHitRadius: 8,
    pointStyle,
    pointBorderColor: css("--surface-1"),
    pointBorderWidth: points ? 2 : 0,
    tension: 0,
  };
}

function draw(id, datasets, opts, type = "line") {
  if (charts[id]) charts[id].destroy();
  charts[id] = new Chart($(id), { type, data: { datasets }, options: opts });
}

function legend(el, items) {
  el.replaceChildren();
  for (const it of items) {
    const span = document.createElement("span");
    const key = document.createElement("i");
    if (it.dot) key.className = "dot";
    key.style.background = css(it.color);
    if (it.dash) key.style.background = `repeating-linear-gradient(90deg, ${css(it.color)} 0 4px, transparent 4px 7px)`;
    span.appendChild(key);
    span.appendChild(document.createTextNode(it.label));
    el.appendChild(span);
  }
}

function tile(k, v) {
  const d = document.createElement("div");
  d.className = "tile";
  const vv = document.createElement("div"); vv.className = "v"; vv.textContent = v;
  const kk = document.createElement("div"); kk.className = "k"; kk.textContent = k;
  d.append(vv, kk);
  return d;
}

function renderAll() {
  const r = last.run;
  if (!r) return;
  const n = r.params.n_qubits;
  const qsel = $("#qubit");
  const keep = Math.min(+qsel.value || 0, n - 1);
  qsel.replaceChildren();
  for (let i = 0; i < n; i++) addOption(qsel, i, `q${i}`);
  qsel.value = keep;

  renderTiles(r);
  renderObservables(r, keep);
  renderFidelity(r);
  renderBudget(r);
  renderConvergence(last.conv);
  renderScaling(last.scale);
  $("#diagram").textContent = r.circuit_diagram;
  renderTable(r, keep);
}

function renderTiles(r) {
  const f = r.ideal.fidelity;
  const res = r.resources;
  const el = $("#tiles");
  el.replaceChildren(
    tile("Final fidelity, ideal circuit", fmt(f[f.length - 1])),
    tile("Worst fidelity over time", fmt(Math.min(...f))),
  );
  if (r.hardware) {
    const h = r.hardware.fidelity;
    el.append(tile(`Final fidelity, ${r.hardware.backend || "hardware"}`, fmt(h[h.length - 1])));
  }
  el.append(
    tile("Ancilla qubits", res.ancilla_qubits),
    tile("Total circuit qubits", res.total_qubits),
    tile("Circuit depth (logical)", res.depth),
    tile("Two-qubit gates", res.two_qubit_gates),
    tile("Classical density matrix", bytes(r.memory.density_matrix)),
  );
  if (r.hardware && r.hardware.device_resources) {
    el.append(tile("Depth on device (routed)", r.hardware.device_resources.depth));
  }
}

function renderObservables(r, q) {
  const items = [
    { label: "Lindblad (QuTiP)", color: SERIES.lindblad },
    { label: `Circuit, ideal: ${r.strategy.name}`, color: SERIES.ideal, dot: true },
  ];
  if (r.hardware) items.push({ label: `Circuit on ${r.hardware.backend || "hardware"}`, color: SERIES.hardware, dot: true });
  legend($("#legend-main"), items);

  for (const [id, key, title] of [["#c-pop", "population", "P(|1⟩)"], ["#c-coh", "coherence", "|ρ01|"]]) {
    const ds = [
      lineSet("Lindblad", r.reference.times, r.reference[key][q], SERIES.lindblad),
      lineSet("Circuit (ideal)", r.ideal.times, r.ideal[key][q], SERIES.ideal, { points: true, line: false }),
    ];
    if (r.hardware) ds.push(lineSet("Circuit (hardware)", r.hardware.times, r.hardware[key][q], SERIES.hardware, { points: true, line: false, pointStyle: "rectRot" }));
    draw(id, ds, baseOptions({ xTitle: "time t", yTitle: title, yMin: 0, yMax: key === "population" ? 1 : 0.5 }));
  }
}

function renderFidelity(r) {
  const ds = [lineSet("ideal circuit vs Lindblad", r.ideal.times, r.ideal.fidelity, SERIES.ideal, { points: true })];
  if (r.hardware) {
    ds.push(lineSet("hardware vs Lindblad", r.hardware.times, r.hardware.fidelity, SERIES.hardware, { points: true, pointStyle: "rectRot" }));
    ds.push(lineSet("hardware vs ideal circuit", r.hardware.times, r.hardware.fidelity_vs_ideal, SERIES.hardware, { points: true, dash: [5, 4], pointStyle: "triangle" }));
  }
  const all = ds.flatMap((d) => d.data.map((p) => p.y));
  const lo = Math.max(0, Math.floor((Math.min(...all) - 0.01) * 100) / 100);
  draw("#c-fid", ds, baseOptions({ xTitle: "time t", yTitle: "fidelity", yMin: Math.min(lo, 0.99), yMax: 1 }));
}

function renderBudget(r) {
  const el = $("#budget");
  el.replaceChildren();
  const card = (title, value, text) => {
    const c = document.createElement("div"); c.className = "card";
    const h = document.createElement("div"); h.className = "k"; h.textContent = title;
    const v = document.createElement("div"); v.className = "v"; v.style.fontSize = "20px"; v.style.fontWeight = "600"; v.textContent = value;
    const p = document.createElement("p"); p.textContent = text;
    c.append(h, v, p);
    el.appendChild(c);
  };
  const fi = r.ideal.fidelity;
  card("Algorithmic error (Trotter)", `1 − F = ${(1 - fi[fi.length - 1]).toExponential(2)}`,
    "Ideal circuit vs Lindblad at T. Comes from splitting H and the dissipators into separate steps. Shrinks with more steps or higher-order splitting.");
  if (r.hardware) {
    const fh = r.hardware.fidelity_vs_ideal, ft = r.hardware.fidelity;
    card("Hardware error", `1 − F = ${(1 - fh[fh.length - 1]).toExponential(2)}`,
      "Device result vs ideal circuit at the last measured time. Gate errors, readout errors, the device's own T1/T2 and finite shots.");
    card("Total error", `1 − F = ${(1 - ft[ft.length - 1]).toExponential(2)}`,
      "Device result vs Lindblad. This is what your method must keep small: the simulated noise should dominate, not the hardware noise.");
  } else {
    card("Hardware error", "not measured", "Pick a noisy fake device as the backend to separate hardware noise from the simulated environment.");
  }
}

function renderConvergence(c) {
  const note = $("#conv-note");
  if (!c || c.error) { note.textContent = c ? c.error : ""; if (charts["#c-conv"]) charts["#c-conv"].destroy(); return; }
  const guideY = c.steps.map((N) => c.trace_distance[0] * c.steps[0] / N);
  draw("#c-conv", [
    lineSet("trace distance", c.steps, c.trace_distance, SERIES.ideal, { points: true }),
    lineSet("O(1/N) guide", c.steps, guideY, "--text-secondary", { dash: [4, 4] }),
  ], (() => {
    const o = baseOptions({ xTitle: "Trotter steps N", yTitle: "trace distance at T", logX: true, logY: true });
    o.scales.x.afterBuildTicks = (ax) => { ax.ticks = c.steps.map((v) => ({ value: v })); };
    o.scales.x.ticks.callback = (v) => String(v);
    o.scales.x.ticks.maxRotation = 0;
    o.scales.y.ticks.callback = (v) => (Math.log10(v) % 1 === 0 ? Number(v).toExponential(0) : "");
    return o;
  })());
  note.textContent = c.order_estimate == null ? "" :
    `Fitted slope ${c.order_estimate.toFixed(2)}: error ∝ N^${c.order_estimate.toFixed(2)}. First-order splitting gives about −1; second-order would give about −2.`;
}

function renderScaling(s) {
  if (!s || s.error) return;
  const keys = Object.keys(s.strategies);
  legend($("#legend-scale"), keys.map((k) => ({ label: s.strategies[k].name, color: STRATEGY_SLOT[k] || "--series-3", dot: true })));
  const mk = (xs, field, axis) => keys.map((k) => lineSet(s.strategies[k].name, xs, s.strategies[k][axis].map((d) => d[field]), STRATEGY_SLOT[k] || "--series-3", { points: true }));
  noteCoincide("#c-s2q", s, "two_qubit_gates", "vs_steps");
  draw("#c-sq", mk(s.steps, "total_qubits", "vs_steps"), baseOptions({ xTitle: "Trotter steps N", yTitle: "qubits", yMin: 0 }));
  draw("#c-s2q", mk(s.steps, "two_qubit_gates", "vs_steps"), baseOptions({ xTitle: "Trotter steps N", yTitle: "two-qubit gates", yMin: 0 }));
  draw("#c-sn", mk(s.qubits, "total_qubits", "vs_qubits"), baseOptions({ xTitle: "system qubits n", yTitle: "circuit qubits", yMin: 0 }));
  const mem = s.classical_memory.map((m) => m.density_matrix);
  const opts = baseOptions({ xTitle: "system qubits n", yTitle: "bytes", logY: true });
  opts.scales.x.type = "category";
  opts.interaction = { mode: "index", intersect: false };
  opts.scales.y.ticks.callback = (v) => (Math.log10(v) % 1 === 0 ? bytes(v) : "");
  opts.plugins.tooltip.callbacks = { title: (it) => `n = ${it[0].label}`, label: (it) => ` ${bytes(it.parsed.y)} (4^n complex numbers)` };
  if (charts["#c-mem"]) charts["#c-mem"].destroy();
  charts["#c-mem"] = new Chart($("#c-mem"), {
    type: "bar",
    data: { labels: s.qubits, datasets: [{ label: "density matrix", data: mem, backgroundColor: css("--series-1"), borderRadius: 4, borderSkipped: "start" }] },
    options: opts,
  });
}

function noteCoincide(id, s, field, axis) {
  const fig = $(id).closest("figure");
  let note = fig.querySelector(".note");
  if (!note) { note = document.createElement("p"); note.className = "note"; fig.appendChild(note); }
  const keys = Object.keys(s.strategies);
  const same = [];
  for (let i = 0; i < keys.length; i++) for (let j = i + 1; j < keys.length; j++) {
    const a = s.strategies[keys[i]][axis].map((d) => d[field]);
    const b = s.strategies[keys[j]][axis].map((d) => d[field]);
    if (a.every((v, k) => v === b[k])) same.push(`${s.strategies[keys[i]].name} and ${s.strategies[keys[j]].name}`);
  }
  note.textContent = same.length ? `Lines overlap: ${same.join("; ")} use identical counts.` : "";
}

function renderTable(r, q) {
  const wrap = $("#table-wrap");
  const ref = new Map(r.reference.times.map((t, i) => [t.toFixed(9), i]));
  const hw = r.hardware ? new Map(r.hardware.times.map((t, i) => [t.toFixed(9), i])) : null;
  const head = ["t", "P1 Lindblad", "P1 circuit", "|ρ01| Lindblad", "|ρ01| circuit", "F circuit"];
  if (hw) head.push("P1 hardware", "F hardware");
  const table = document.createElement("table");
  const tr = document.createElement("tr");
  for (const h of head) { const th = document.createElement("th"); th.textContent = h; tr.appendChild(th); }
  table.appendChild(tr);
  r.ideal.times.forEach((t, i) => {
    const key = t.toFixed(9);
    const j = ref.get(key);
    const row = [fmt(t, 3), fmt(r.reference.population[q][j]), fmt(r.ideal.population[q][i]),
      fmt(r.reference.coherence[q][j]), fmt(r.ideal.coherence[q][i]), fmt(r.ideal.fidelity[i])];
    if (hw) {
      const h = hw.get(key);
      row.push(h == null ? "" : fmt(r.hardware.population[q][h]), h == null ? "" : fmt(r.hardware.fidelity[h]));
    }
    const rr = document.createElement("tr");
    for (const c of row) { const td = document.createElement("td"); td.textContent = c; rr.appendChild(td); }
    table.appendChild(rr);
  });
  wrap.replaceChildren(table);
}

$("#qubit").addEventListener("change", () => {
  const q = +$("#qubit").value;
  renderObservables(last.run, q);
  renderTable(last.run, q);
});

$("#download").addEventListener("click", () => {
  const blob = new Blob([JSON.stringify(last, null, 1)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = "comparison.json";
  a.click();
});

// ------------------------------------------------------------ theme
$("#theme").addEventListener("click", () => {
  const root = document.documentElement;
  const dark = root.dataset.theme ? root.dataset.theme === "dark" : matchMedia("(prefers-color-scheme: dark)").matches;
  root.dataset.theme = dark ? "light" : "dark";
  renderAll();
});

// ------------------------------------------------------------ IBM
async function refreshJobs() {
  const jobs = await (await fetch("/api/ibm/jobs")).json();
  const ul = $("#ibm-jobs");
  ul.replaceChildren();
  for (const j of jobs) {
    const li = document.createElement("li");
    li.textContent = `${j.job_id.slice(0, 12)}… on ${j.backend} (${j.strategy})`;
    const b = document.createElement("button");
    b.type = "button"; b.className = "ghost"; b.textContent = "Fetch";
    b.addEventListener("click", () => fetchJob(j.job_id));
    li.appendChild(b);
    ul.appendChild(li);
  }
}

async function fetchJob(id) {
  setStatus(`Checking IBM job ${id}…`, "busy");
  try {
    const r = await fetch(`/api/ibm/job/${id}`);
    const j = await r.json();
    if (!r.ok) throw new Error(j.error);
    if (j.status !== "DONE") { setStatus(`Job ${id} status: ${j.status}. Try again later.`); return; }
    last = { run: j, conv: last.conv, scale: last.scale };
    renderAll();
    setStatus(`Loaded results of IBM job ${id} from ${j.backend}.`);
  } catch (e) {
    setStatus(e.message, "error");
  }
}

$("#ibm-submit").addEventListener("click", async () => {
  setStatus("Transpiling and submitting to IBM Quantum…", "busy");
  try {
    const j = await post("/api/ibm/submit", readParams());
    setStatus(`Submitted job ${j.job_id} (${j.n_circuits} circuits) to ${j.backend}.`);
    refreshJobs();
  } catch (e) {
    setStatus(e.message, "error");
  }
});

init().then(() => {
  // open http://127.0.0.1:8050/#autorun (or #autorun=fake_fez) to run on load
  const m = location.hash.match(/^#autorun(?:=(\w+))?$/);
  if (m) {
    if (m[1]) { form.elements.backend.value = m[1]; toggleShotOpts(); }
    form.requestSubmit();
  }
});
