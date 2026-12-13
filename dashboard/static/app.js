// Akari dashboard front-end. Talks to dashboard/server.py.
//
// Two panes (A and B) run two algorithms on the same puzzle, one after the
// other so the timings stay fair. The replay is driven by TIME, not by
// frame number: every recorded frame carries `t`, the seconds since its run
// started, and one shared clock (in algorithm seconds) shows on each board
// the last frame produced before that moment. Both boards therefore move at
// their true relative speed: a run that took 2 ms finishes at 2 ms on the
// shared axis while a 40 ms run keeps going. The clock is slowed down so
// the longest run lasts "replay length" seconds on screen.
//
// Cell codes (must match src/encoding.py):
//   0..4 numbered black, -1 black, -2 empty, -3 lit, -4 bulb
const BLACK = -1, EMPTY = -2, LIT = -3, BULB = -4;

const $ = (id) => document.getElementById(id);
const els = {
  puzzle: $("puzzle"), run: $("run"), status: $("status"), panes: $("panes"),
  play: $("play"), scrub: $("scrub"), clock: $("clock"),
  speed: $("speed"), speedLabel: $("speed-label"), comparison: $("comparison"),
  history: document.querySelector("#history tbody"), clear: $("clear"),
  generate: $("generate"), genRows: $("gen-rows"), genCols: $("gen-cols"),
  genBlack: $("gen-black"), genNumbers: $("gen-numbers"),
  pause: $("pause"), stop: $("stop"),
};

let algorithms = [];
let puzzle = null;      // {name, rows, cols, grid}
let clock = 0;          // shared replay position, in algorithm seconds
let rafId = null;       // requestAnimationFrame handle while playing
let lastTs = 0;
// Pause state of the algorithm currently running on the server.
const exec = { paused: false, since: 0, total: 0 };   // total/since in ms
const pausedMs = () => exec.total + (exec.paused ? performance.now() - exec.since : 0);

async function api(path, options) {
  const res = await fetch(path, options);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

const fmtTime = (s) => (s < 1e-3 ? `${(s * 1e6).toFixed(0)} µs`
                      : s < 1 ? `${(s * 1000).toFixed(3)} ms` : `${s.toFixed(3)} s`);

// Placeholder of a pane's params field (every param has a default).
const PARAM_HINTS = {
  backtracking: "",
  genetic: "seed=1 population_size=150 max_generations=1500 " +
           "init_bulb_rate=0.05 crossover=block add_rate=0.005 remove_rate=0.02 " +
           "tournament_size=3 elite_count=2",
  memetic: "seed=1 population_size=30 repair_rounds=5 " +
           "init_bulb_rate=0.05 crossover=block add_rate=0.01 remove_rate=0.05 " +
           "tournament_size=3 elite_count=2",
};
const DEFAULT_A = "backtracking";
const DEFAULT_B = "memetic";

// "seed=1 crossover=uniform add_rate=0.2" -> {seed: 1, crossover: "uniform", add_rate: 0.2}
function parseParams(text) {
  const params = {};
  for (const token of text.trim().split(/\s+/).filter(Boolean)) {
    const eq = token.indexOf("=");
    if (eq < 1) throw new Error(`Bad parameter "${token}": use key=value`);
    const key = token.slice(0, eq);
    const raw = token.slice(eq + 1);
    params[key] = raw === "true" ? true : raw === "false" ? false
                : raw !== "" && !isNaN(Number(raw)) ? Number(raw) : raw;
  }
  return params;
}

const countBulbs = (state) => state.flat().filter((v) => v === BULB).length;

function formatStat(v) {
  if (Array.isArray(v)) {
    return v.length > 12 ? `${v.slice(0, 6).join(", ")} … ${v.slice(-3).join(", ")} (${v.length})`
                         : v.join(", ");
  }
  if (v && typeof v === "object") return Object.entries(v).map(([k, x]) => `${k}=${x}`).join("  ");
  return v;
}

function collectBadCells(report) {
  const bad = new Set();
  report.unlit.forEach(([r, c]) => bad.add(`${r},${c}`));
  report.conflicts.forEach(([a, b]) => { bad.add(a.join(",")); bad.add(b.join(",")); });
  report.numbers.forEach(({ cell }) => bad.add(cell.join(",")));
  report.on_black.forEach(([r, c]) => bad.add(`${r},${c}`));
  return bad;
}

// Index of the last frame with frame.t <= t (frames are in time order).
function frameAt(frames, t) {
  let lo = 0, hi = frames.length - 1;
  while (lo < hi) {
    const mid = (lo + hi + 1) >> 1;
    if (frames[mid].t <= t) lo = mid; else hi = mid - 1;
  }
  return lo;
}

// ====================================================================== Pane
class Pane {
  constructor(id, color) {
    this.id = id;
    const node = $("pane-template").content.firstElementChild.cloneNode(true);
    node.style.setProperty("--pane-color", color);
    this.root = node;
    this.q = (sel) => node.querySelector(sel);
    this.select = this.q(".algorithm");
    this.select.addEventListener("change", () => { this.showHint(); this.reset(); refreshTimeline(); });
    this.board = this.q(".board");
    this.cells = [];
    this.cols = 1;
    this.result = null;   // last /api/run payload
    this.error = null;
    this.shown = -1;      // frame index currently painted
    // Numbers scale with the board.
    new ResizeObserver(() => {
      this.board.style.fontSize = `${(this.board.clientWidth / this.cols) * 0.5}px`;
    }).observe(this.board);
  }

  get frames() { return this.result ? this.result.frames : []; }
  get duration() { return this.result ? this.result.elapsed_seconds : 0; }

  fillAlgorithms(defaultKey) {
    const groups = {};
    algorithms.forEach((a) => (groups[a.category] ||= []).push(a));
    this.select.innerHTML = Object.entries(groups).map(([cat, list]) =>
      `<optgroup label="${cat}">${list.map((a) =>
        `<option value="${a.key}">${a.name}</option>`).join("")}</optgroup>`).join("");
    if (defaultKey) this.select.value = defaultKey;
    this.showHint();
  }

  showHint() { this.q(".params").placeholder = PARAM_HINTS[this.select.value] || ""; }

  buildBoard(rows, cols) {
    this.board.innerHTML = "";
    this.cols = cols;
    this.board.style.setProperty("--ratio", `${cols} / ${rows}`);
    this.board.style.gridTemplateColumns = `repeat(${cols}, 1fr)`;
    this.board.style.gridTemplateRows = `repeat(${rows}, 1fr)`;
    this.board.style.fontSize = `${(this.board.clientWidth / cols) * 0.5}px`;
    this.cells = [];
    for (let i = 0; i < rows * cols; i++) {
      const div = document.createElement("div");
      this.board.appendChild(div);
      this.cells.push(div);
    }
  }

  paint(state, badCells) {
    const cols = state[0].length;
    state.forEach((row, r) => row.forEach((code, c) => {
      const div = this.cells[r * cols + c];
      let cls = "cell ";
      let html = "";
      if (code >= 0) { cls += "s-black"; html = String(code); }
      else if (code === BLACK) cls += "s-black";
      else if (code === LIT) cls += "s-lit";
      else if (code === BULB) { cls += "s-bulb"; html = "<i></i>"; }
      else cls += "s-empty";
      if (badCells && badCells.has(`${r},${c}`)) cls += " bad";
      if (div.className !== cls) div.className = cls;
      if (div.innerHTML !== html) div.innerHTML = html;
    }));
  }

  // Back to the bare puzzle (new puzzle, new algorithm, or before a run).
  reset() {
    this.result = null;
    this.error = null;
    this.shown = -1;
    if (puzzle) { this.buildBoard(puzzle.rows, puzzle.cols); this.paint(puzzle.grid); }
    this.root.classList.remove("running", "paused", "done");
    this.q(".time").textContent = "—";
    this.q(".note").textContent = "";
    this.q(".result").innerHTML = "";
    this.q(".lane-track").style.width = "0";
    this.setStatus("");
  }

  setStatus(text, kind = "") {
    const el = this.q(".pane-status");
    el.textContent = text;
    el.className = `pane-status ${kind}`;
  }

  async run() {
    this.reset();
    this.root.classList.add("running");
    Object.assign(exec, { paused: false, since: 0, total: 0 });
    showExecControls(this);
    const t0 = performance.now();      // live counter while waiting (pauses excluded)
    const live = setInterval(() => {
      this.q(".time").textContent = fmtTime((performance.now() - t0 - pausedMs()) / 1000);
    }, 31);
    try {
      this.result = await api("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ algorithm: this.select.value, puzzle: puzzle.name,
                               params: parseParams(this.q(".params").value) }),
      });
      this.badCells = collectBadCells(this.result.report);
      this.q(".time").textContent = fmtTime(this.duration);
      this.showResult();
    } catch (err) {
      this.error = err.message;
      this.q(".time").textContent = "—";
      this.setStatus(err.message, "error");
    } finally {
      clearInterval(live);
      this.root.classList.remove("running", "paused");
      showExecControls(null);
    }
  }

  showResult() {
    const r = this.result;
    const rows = [
      ["iterations", r.iterations],
      ["violations", r.report.total_violations],
      ["unlit / conflicts / numbers",
        `${r.report.unlit.length} / ${r.report.conflicts.length} / ${r.report.numbers.length}`],
      ["bulbs", countBulbs(r.final_state)],
      ["frames", r.frames.length],
    ];
    if (r.fitness !== null && r.fitness !== undefined) rows.push(["fitness", r.fitness]);
    for (const [k, v] of Object.entries(r.stats || {})) rows.push([k, formatStat(v)]);
    this.q(".result").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
  }

  // Show the state of this run at algorithm time t (total = shared axis length).
  showAt(t, total) {
    const n = this.frames.length;
    if (!n) return;
    const done = t >= this.duration;
    const i = done ? n - 1 : frameAt(this.frames, t);
    if (i !== this.shown) {
      this.paint(this.frames[i].state, done ? this.badCells : null);
      const f = this.frames[i];
      const stats = Object.entries(f.stats || {}).map(([k, v]) => `${k}=${v}`).join("  ");
      this.q(".note").textContent = done ? "" : `${f.note}${stats ? "  " + stats : ""}`;
      this.shown = i;
    }
    this.q(".time").textContent = fmtTime(done ? this.duration : t);
    this.root.classList.toggle("done", done);
    if (done) {
      const ok = this.result.solved;
      const stopped = (this.result.stats || {}).result === "stopped by user";
      this.setStatus(ok ? "solved" : stopped ? "stopped" : "not solved", ok ? "ok" : "error");
    } else {
      this.setStatus("");
    }
    this.q(".lane-track").style.width = `${total ? (this.duration / total) * 100 : 0}%`;
    this.q(".lane-fill").style.width = `${this.duration ? Math.min(t / this.duration, 1) * 100 : 100}%`;
  }
}

const paneA = new Pane("A", "var(--a)");
const paneB = new Pane("B", "var(--b)");
const panes = [paneA, paneB];

// ================================================================== playback
// Length of the shared time axis: the slower of the two runs.
const totalTime = () => Math.max(0, ...panes.filter((p) => p.result).map((p) => p.duration));
const replaySeconds = () => Number(els.speed.value);

function showClock(t) {
  const total = totalTime();
  if (!panes.some((p) => p.result)) { els.clock.textContent = "—"; return; }
  clock = Math.max(0, Math.min(t, total));
  panes.forEach((p) => p.showAt(clock, total));
  els.scrub.value = total ? Math.round((clock / total) * 1000) : 1000;
  els.clock.textContent = `${fmtTime(clock)} / ${fmtTime(total)}`;
}

function play() {
  const total = totalTime();
  if (!total) { showClock(total); return; }
  if (clock >= total) showClock(0);
  els.play.textContent = "❚❚";
  lastTs = performance.now();
  const step = (ts) => {
    // real seconds elapsed * (algorithm seconds per real second)
    showClock(clock + ((ts - lastTs) / 1000) * (total / replaySeconds()));
    lastTs = ts;
    if (clock >= total) stop();
    else rafId = requestAnimationFrame(step);
  };
  rafId = requestAnimationFrame(step);
}

function stop() {
  if (rafId !== null) cancelAnimationFrame(rafId);
  rafId = null;
  els.play.textContent = "▶";
}

function refreshTimeline() {
  stop();
  clock = 0;
  showClock(0);
  renderComparison();
}

// ================================================================ comparison
function renderComparison() {
  const a = paneA.result, b = paneB.result;
  if (!a || !b) { els.comparison.innerHTML = ""; return; }
  const lower = (x, y) => (x < y ? "a" : y < x ? "b" : "");
  const metrics = [
    ["Solved", a.solved, b.solved, (x, y) => (x && !y ? "a" : y && !x ? "b" : ""), (v) => (v ? "yes" : "no")],
    ["Time", a.elapsed_seconds, b.elapsed_seconds, lower, fmtTime],
    ["Iterations", a.iterations, b.iterations, lower, String],
    ["Violations", a.report.total_violations, b.report.total_violations, lower, String],
    ["Bulbs", countBulbs(a.final_state), countBulbs(b.final_state), () => "", String],
    ["Frames", a.frames.length, b.frames.length, () => "", String],
  ];
  els.comparison.innerHTML = `
    <thead><tr><th></th><th class="a">${a.algorithm_name}</th><th class="b">${b.algorithm_name}</th></tr></thead>
    <tbody>${metrics.map(([label, x, y, better, fmt]) => {
      const w = better(x, y);
      return `<tr><td>${label}</td><td class="${w === "a" ? "win" : ""}">${fmt(x)}</td>` +
             `<td class="${w === "b" ? "win" : ""}">${fmt(y)}</td></tr>`;
    }).join("")}</tbody>`;
}

// ======================================================= pause / stop a run
let runningPane = null;

function showExecControls(pane) {
  runningPane = pane;
  els.pause.hidden = els.stop.hidden = !pane;
  els.pause.textContent = "Pause";
  els.pause.classList.remove("on");
}

function setPaused(paused) {
  if (paused === exec.paused) return;
  if (paused) Object.assign(exec, { paused: true, since: performance.now() });
  else Object.assign(exec, { paused: false, total: pausedMs() });
  if (!runningPane) return;
  runningPane.root.classList.toggle("paused", paused);
  runningPane.setStatus(paused ? "paused" : "");
  els.pause.textContent = paused ? "Resume" : "Pause";
  els.pause.classList.toggle("on", paused);
}

// The button reacts at once; the server call follows (undone if it fails,
// e.g. the run ended in between).
async function togglePause() {
  if (!runningPane) return;
  const pane = runningPane;
  const pausing = !exec.paused;
  setPaused(pausing);
  try {
    await api("/api/control", { method: "POST",
      body: JSON.stringify({ action: pausing ? "pause" : "resume" }) });
  } catch {
    if (runningPane === pane) setPaused(!pausing);
  }
}

async function stopRun() {
  if (!runningPane) return;
  try {
    await api("/api/control", { method: "POST", body: JSON.stringify({ action: "stop" }) });
  } catch { return; }
  setPaused(false);
}

// =================================================================== actions
function setStatus(text, kind = "") {
  els.status.textContent = text;
  els.status.className = `status ${kind}`;
}

function setBusy(busy) {
  els.run.disabled = els.generate.disabled = els.puzzle.disabled = busy;
  panes.forEach((p) => { p.select.disabled = busy; });
}

async function loadPuzzle() {
  stop();
  puzzle = await api(`/api/puzzle?name=${encodeURIComponent(els.puzzle.value)}`);
  panes.forEach((p) => p.reset());
  refreshTimeline();
}

async function run() {
  stop();
  setBusy(true);
  setStatus("");
  panes.forEach((p) => p.reset());
  refreshTimeline();
  for (const p of panes) await p.run();   // sequential on purpose (fair timings)
  setBusy(false);
  refreshTimeline();
  play();
  refreshHistory();
}

function fillPuzzles(names, selected) {
  els.puzzle.innerHTML = names.map((p) => `<option>${p}</option>`).join("");
  if (selected) els.puzzle.value = selected;
}

// New random solvable puzzle (kept on the server for this session).
async function generate() {
  const pct = (el) => (el.value === "" ? "" : Number(el.value) / 100);
  setBusy(true);
  setStatus("");
  try {
    const g = await api("/api/generate", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        rows: els.genRows.value, cols: els.genCols.value,
        black_rate: pct(els.genBlack), number_rate: pct(els.genNumbers),
      }),
    });
    const { puzzles } = await api("/api/puzzles");
    fillPuzzles(puzzles, g.name);
    await loadPuzzle();
  } catch (err) {
    setStatus(err.message, "error");
  }
  setBusy(false);
}

async function refreshHistory() {
  const { history } = await api("/api/history");
  els.history.innerHTML = history.map((h, i) => `
    <tr>
      <td>${i + 1}</td><td>${h.algorithm_name}</td><td>${h.puzzle}</td>
      <td class="${h.solved ? "yes" : "no"}">${h.solved ? "✓" : "✗"}</td>
      <td class="num">${fmtTime(h.elapsed_seconds)}</td><td class="num">${h.iterations}</td>
    </tr>`).reverse().join("");
}

async function init() {
  els.panes.append(paneA.root, paneB.root);
  const [{ algorithms: algos }, { puzzles }] = await Promise.all([
    api("/api/algorithms"), api("/api/puzzles"),
  ]);
  algorithms = algos;
  const pick = (key, i) => (algorithms.find((a) => a.key === key)
    || algorithms[i] || algorithms[0] || {}).key;
  paneA.fillAlgorithms(pick(DEFAULT_A, 0));
  paneB.fillAlgorithms(pick(DEFAULT_B, 1));
  fillPuzzles(puzzles);
  await loadPuzzle();
  refreshHistory();
}

els.puzzle.addEventListener("change", loadPuzzle);
els.run.addEventListener("click", run);
els.generate.addEventListener("click", generate);
els.pause.addEventListener("click", togglePause);
els.stop.addEventListener("click", stopRun);
els.play.addEventListener("click", () => (rafId !== null ? stop() : play()));
els.scrub.addEventListener("input", () => {
  stop();
  showClock((Number(els.scrub.value) / 1000) * totalTime());
});
els.speed.addEventListener("input", () => { els.speedLabel.textContent = `${els.speed.value} s`; });
els.clear.addEventListener("click", async () => {
  await api("/api/history/clear", { method: "POST" });
  refreshHistory();
});
document.addEventListener("keydown", (e) => {
  if (e.code === "Space" && !["INPUT", "SELECT", "TEXTAREA", "BUTTON"].includes(e.target.tagName)) {
    e.preventDefault();
    if (runningPane) togglePause();         // while computing: pause the algorithm
    else rafId !== null ? stop() : play();  // otherwise: pause the replay
  }
});

init().catch((err) => setStatus(err.message, "error"));
