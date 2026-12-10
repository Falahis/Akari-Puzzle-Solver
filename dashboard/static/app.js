// Akari dashboard front-end. Talks to dashboard/server.py.
//
// The page is made of "panes" (algorithm selector + timer + board + result).
// Single mode shows pane A; Compare mode shows A and B side by side on the
// same puzzle. Both panes share one Run button and one playback bar.
//
// Cell codes (must match src/encoding.py):
//   0..4 numbered black, -1 black, -2 empty, -3 lit, -4 bulb
const BLACK = -1, EMPTY = -2, LIT = -3, BULB = -4;

const $ = (id) => document.getElementById(id);
const els = {
  puzzle: $("puzzle"), run: $("run"), status: $("status"), panes: $("panes"),
  modeSingle: $("mode-single"), modeCompare: $("mode-compare"),
  first: $("first"), prev: $("prev"), play: $("play"), next: $("next"), last: $("last"),
  scrub: $("scrub"), tickLabel: $("tick-label"), speed: $("speed"),
  speedLabel: $("speed-label"), sync: $("sync"), comparison: $("comparison"),
  history: document.querySelector("#history tbody"), clear: $("clear"),
};

let algorithms = [];
let puzzle = null;      // {name, rows, cols, grid}
let compare = false;
let tick = 0;           // shared playback position
let playTimer = null;

async function api(path, options) {
  const res = await fetch(path, options);
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || res.statusText);
  return data;
}

const fmtTime = (s) => (s < 1 ? `${(s * 1000).toFixed(3)} ms` : `${s.toFixed(3)} s`);
const countBulbs = (state) => state.flat().filter((v) => v === BULB).length;

// ====================================================================== Pane
class Pane {
  constructor(id, color) {
    this.id = id;
    const node = $("pane-template").content.firstElementChild.cloneNode(true);
    node.style.setProperty("--pane-color", color);
    this.root = node;
    this.q = (sel) => node.querySelector(sel);
    this.q(".badge").textContent = id;
    this.select = this.q(".algorithm");
    this.select.addEventListener("change", () => { this.showDescription(); this.reset(); updateAfterRun(); });
    this.cells = [];
    this.result = null;   // last /api/run payload
    this.error = null;
    this.live = null;
  }

  get algorithm() { return algorithms.find((a) => a.key === this.select.value); }
  get frames() { return this.result ? this.result.frames : []; }

  fillAlgorithms(defaultKey) {
    const groups = {};
    algorithms.forEach((a) => (groups[a.category] ||= []).push(a));
    this.select.innerHTML = Object.entries(groups).map(([cat, list]) =>
      `<optgroup label="${cat}">${list.map((a) =>
        `<option value="${a.key}">${a.name}</option>`).join("")}</optgroup>`).join("");
    if (defaultKey) this.select.value = defaultKey;
    this.showDescription();
  }

  showDescription() {
    this.q(".desc").textContent = this.algorithm ? this.algorithm.description : "";
  }

  buildBoard(rows, cols) {
    const board = this.q(".board");
    board.innerHTML = "";
    board.style.gridTemplateColumns = `repeat(${cols}, 1fr)`;
    board.style.gridTemplateRows = `repeat(${rows}, 1fr)`;
    board.style.aspectRatio = `${cols} / ${rows}`;
    board.style.fontSize = `${Math.max(10, 260 / Math.max(rows, cols))}px`;
    this.cells = [];
    for (let i = 0; i < rows * cols; i++) {
      const div = document.createElement("div");
      board.appendChild(div);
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
      div.className = cls;
      div.innerHTML = html;
      div.title = `(${r}, ${c}) code ${code}`;
    }));
  }

  // Back to the bare puzzle (new puzzle, new algorithm, or before a run).
  reset() {
    this.result = null;
    this.error = null;
    if (puzzle) {
      this.buildBoard(puzzle.rows, puzzle.cols);
      this.paint(puzzle.grid);
    }
    this.q(".time").textContent = "0.000 s";
    this.q(".timer").classList.remove("waiting");
    this.q(".frame-label").textContent = "frame 0 / 0";
    this.q(".note").textContent = "";
    this.q(".result").innerHTML = "";
    this.setStatus("");
  }

  setStatus(text, kind = "") {
    const el = this.q(".pane-status");
    el.textContent = text;
    el.className = `pane-status ${kind}`;
  }

  waiting() {
    this.reset();
    this.q(".timer").classList.add("waiting");
    this.q(".time").textContent = "waiting…";
  }

  async run() {
    this.reset();
    this.setStatus("Running…");
    // Live counter while waiting; replaced by the server-measured time.
    const t0 = performance.now();
    this.live = setInterval(() => {
      this.q(".time").textContent = `${((performance.now() - t0) / 1000).toFixed(3)} s`;
    }, 31);
    try {
      this.result = await api("/api/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ algorithm: this.select.value, puzzle: puzzle.name }),
      });
      const r = this.result;
      this.badCells = collectBadCells(r.report);
      this.q(".time").textContent = fmtTime(r.elapsed_seconds);
      this.setStatus(r.solved ? "Solved ✓" : "Not a valid solution", r.solved ? "ok" : "error");
      this.showResult();
    } catch (err) {
      this.error = err.message;
      this.q(".time").textContent = "—";
      this.setStatus(err.message, "error");
    } finally {
      clearInterval(this.live);
    }
  }

  showResult() {
    const r = this.result;
    const rows = [
      ["Iterations", r.iterations],
      ["Violations", r.report.total_violations],
      ["Unlit / conflicts / numbers",
        `${r.report.unlit.length} / ${r.report.conflicts.length} / ${r.report.numbers.length}`],
      ["Bulbs", countBulbs(r.final_state)],
    ];
    if (r.fitness !== null && r.fitness !== undefined) rows.push(["Fitness", r.fitness]);
    for (const [k, v] of Object.entries(r.stats || {})) rows.push([k, v]);
    this.q(".result").innerHTML = rows.map(([k, v]) => `<dt>${k}</dt><dd>${v}</dd>`).join("");
  }

  // Show the frame that matches the shared playback position.
  showTick(t, maxLen) {
    const n = this.frames.length;
    if (!n) return;
    let i;
    if (els.sync.value === "progress" && compare && maxLen > 1) {
      i = Math.round((t * (n - 1)) / (maxLen - 1));
    } else {
      i = Math.min(t, n - 1);
    }
    const f = this.frames[i];
    const isLast = i === n - 1;
    this.paint(f.state, isLast ? this.badCells : null);
    this.q(".frame-label").textContent =
      `frame ${i + 1} / ${n}${isLast && t > i ? "  (finished)" : ""}`;
    const stats = Object.entries(f.stats || {}).map(([k, v]) => `${k}=${v}`).join("  ");
    this.q(".note").textContent = `step ${f.step}: ${f.note}${stats ? "   " + stats : ""}`;
  }
}

function collectBadCells(report) {
  const bad = new Set();
  report.unlit.forEach(([r, c]) => bad.add(`${r},${c}`));
  report.conflicts.forEach(([a, b]) => { bad.add(a.join(",")); bad.add(b.join(",")); });
  report.numbers.forEach(({ cell }) => bad.add(cell.join(",")));
  report.on_black.forEach(([r, c]) => bad.add(`${r},${c}`));
  return bad;
}

const paneA = new Pane("A", "var(--a)");
const paneB = new Pane("B", "var(--b)");
const activePanes = () => (compare ? [paneA, paneB] : [paneA]);

// ================================================================== playback
const maxFrames = () => Math.max(0, ...activePanes().map((p) => p.frames.length));

function showTick(t) {
  const max = maxFrames();
  if (!max) return;
  tick = Math.max(0, Math.min(t, max - 1));
  activePanes().forEach((p) => p.showTick(tick, max));
  els.scrub.max = max - 1;
  els.scrub.value = tick;
  els.tickLabel.textContent = `${tick + 1} / ${max}`;
  if (tick === max - 1) stop();
}

function play() {
  if (!maxFrames()) return;
  if (tick >= maxFrames() - 1) showTick(0);
  els.play.textContent = "⏸";
  const step = () => {
    showTick(tick + 1);
    if (playTimer !== null) playTimer = setTimeout(step, 1000 / Number(els.speed.value));
  };
  playTimer = setTimeout(step, 1000 / Number(els.speed.value));
}

function stop() {
  clearTimeout(playTimer);
  playTimer = null;
  els.play.textContent = "▶";
}

function resetPlayback() {
  stop();
  tick = 0;
  els.scrub.max = 0;
  els.scrub.value = 0;
  els.tickLabel.textContent = "0 / 0";
}

// ================================================================ comparison
function renderComparison() {
  const a = paneA.result, b = paneB.result;
  if (!compare || !a || !b) {
    const why = paneA.error || paneB.error;
    els.comparison.innerHTML = `<p class="muted">${why
      ? "One of the runs failed, so there is nothing to compare."
      : "Run both algorithms to compare them."}</p>`;
    return;
  }
  // [label, valueA, valueB, how to pick the better one, formatter]
  const lower = (x, y) => (x < y ? "a" : y < x ? "b" : "");
  const metrics = [
    ["Solved", a.solved, b.solved, (x, y) => (x && !y ? "a" : y && !x ? "b" : ""), (v) => (v ? "yes" : "no")],
    ["Time", a.elapsed_seconds, b.elapsed_seconds, lower, fmtTime],
    ["Iterations", a.iterations, b.iterations, lower, String],
    ["Violations", a.report.total_violations, b.report.total_violations, lower, String],
    ["Bulbs", countBulbs(a.final_state), countBulbs(b.final_state), () => "", String],
    ["Replay frames", a.frames.length, b.frames.length, () => "", String],
  ];
  const rows = metrics.map(([label, x, y, better, fmt]) => {
    const w = better(x, y);
    return `<tr><td>${label}</td><td class="${w === "a" ? "win" : ""}">${fmt(x)}</td>` +
           `<td class="${w === "b" ? "win" : ""}">${fmt(y)}</td></tr>`;
  }).join("");
  els.comparison.innerHTML = `
    <table class="cmp">
      <thead><tr><th></th><th class="a">A · ${a.algorithm_name}</th><th class="b">B · ${b.algorithm_name}</th></tr></thead>
      <tbody>${rows}</tbody>
    </table>
    <p class="verdict">${verdict(a, b)}</p>`;
}

function verdict(a, b) {
  const name = (r, id) => `${id} (${r.algorithm_name})`;
  if (a.solved !== b.solved) {
    return a.solved ? `Only ${name(a, "A")} found a valid solution.`
                    : `Only ${name(b, "B")} found a valid solution.`;
  }
  if (!a.solved) {
    const va = a.report.total_violations, vb = b.report.total_violations;
    if (va === vb) return `Neither solved the puzzle; both end with ${va} violations.`;
    return `Neither solved the puzzle; ${va < vb ? name(a, "A") : name(b, "B")} got closer ` +
           `(${Math.min(va, vb)} vs ${Math.max(va, vb)} violations).`;
  }
  const [fast, slow, fid] = a.elapsed_seconds <= b.elapsed_seconds ? [a, b, "A"] : [b, a, "B"];
  const ratio = fast.elapsed_seconds > 0 ? slow.elapsed_seconds / fast.elapsed_seconds : Infinity;
  return `Both solved it; ${name(fast, fid)} was ${ratio === Infinity ? "much" : ratio.toFixed(1) + "×"} faster.`;
}

// =================================================================== actions
function setStatus(text, kind = "") {
  els.status.textContent = text;
  els.status.className = `status ${kind}`;
}

function setMode(isCompare) {
  compare = isCompare;
  document.body.classList.toggle("is-compare", compare);
  els.panes.className = `panes ${compare ? "compare" : "single"}`;
  els.modeSingle.classList.toggle("on", !compare);
  els.modeCompare.classList.toggle("on", compare);
  els.modeSingle.setAttribute("aria-pressed", String(!compare));
  els.modeCompare.setAttribute("aria-pressed", String(compare));
  els.run.textContent = compare ? "Run both" : "Run";
  paneB.root.hidden = !compare;
  updateAfterRun();
}

// Re-sync playback + comparison after anything that changes the panes.
function updateAfterRun() {
  resetPlayback();
  if (maxFrames()) showTick(0);
  renderComparison();
}

async function loadPuzzle() {
  stop();
  puzzle = await api(`/api/puzzle?name=${encodeURIComponent(els.puzzle.value)}`);
  [paneA, paneB].forEach((p) => p.reset());
  updateAfterRun();
}

async function run() {
  stop();
  els.run.disabled = true;
  els.puzzle.disabled = els.modeSingle.disabled = els.modeCompare.disabled = true;
  const panes = activePanes();
  setStatus(compare ? "Running A, then B (one at a time so timings are fair)…" : "Running…");
  panes.forEach((p) => p.waiting());
  resetPlayback();
  renderComparison();
  for (const p of panes) await p.run();   // sequential on purpose
  const ok = panes.filter((p) => p.result).length;
  setStatus(ok === panes.length ? "Done. Replaying…" : "Finished with errors.", ok === panes.length ? "ok" : "error");
  els.run.disabled = false;
  els.puzzle.disabled = els.modeSingle.disabled = els.modeCompare.disabled = false;
  updateAfterRun();
  if (maxFrames()) play();
  refreshHistory();
}

async function refreshHistory() {
  const { history } = await api("/api/history");
  els.history.innerHTML = history.map((h, i) => `
    <tr>
      <td>${i + 1}</td><td>${h.algorithm_name}</td><td>${h.puzzle}</td>
      <td class="${h.solved ? "yes" : "no"}">${h.solved ? "yes" : "no"}</td>
      <td class="num">${fmtTime(h.elapsed_seconds)}</td><td class="num">${h.iterations}</td>
    </tr>`).reverse().join("");
}

async function init() {
  els.panes.append(paneA.root, paneB.root);
  const [{ algorithms: algos }, { puzzles }] = await Promise.all([
    api("/api/algorithms"), api("/api/puzzles"),
  ]);
  algorithms = algos;
  paneA.fillAlgorithms(algorithms[0] && algorithms[0].key);
  paneB.fillAlgorithms(algorithms[1] ? algorithms[1].key : algorithms[0] && algorithms[0].key);
  els.puzzle.innerHTML = puzzles.map((p) => `<option>${p}</option>`).join("");
  setMode(false);
  await loadPuzzle();
  refreshHistory();
}

els.puzzle.addEventListener("change", loadPuzzle);
els.modeSingle.addEventListener("click", () => setMode(false));
els.modeCompare.addEventListener("click", () => setMode(true));
els.run.addEventListener("click", run);
els.play.addEventListener("click", () => (playTimer ? stop() : play()));
els.first.addEventListener("click", () => { stop(); showTick(0); });
els.prev.addEventListener("click", () => { stop(); showTick(tick - 1); });
els.next.addEventListener("click", () => { stop(); showTick(tick + 1); });
els.last.addEventListener("click", () => { stop(); showTick(maxFrames() - 1); });
els.scrub.addEventListener("input", () => { stop(); showTick(Number(els.scrub.value)); });
els.sync.addEventListener("change", () => showTick(tick));
els.speed.addEventListener("input", () => { els.speedLabel.textContent = `${els.speed.value} fps`; });
els.clear.addEventListener("click", async () => {
  await api("/api/history/clear", { method: "POST" });
  refreshHistory();
});

init().catch((err) => setStatus(err.message, "error"));
