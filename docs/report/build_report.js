// Builds docs/report/Akari_Project_Report.docx from this script, the
// figures in docs/report/figures/ and the experiment results in results/.
//
//   npm install docx                      # once, anywhere on NODE_PATH
//   python -m experiments.comparison      # results/*.csv   (~15 min)
//   python -m experiments.results         # results/summary.csv + plots
//   (cd docs/report/figures/src && for f in *.dot; do dot -Tpng $f -o ../${f%.dot}.png; done)
//   node docs/report/build_report.js
//
// Text in [square brackets, grey italics] is guidance for the team: replace it.

const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, HeadingLevel, AlignmentType, ImageRun,
  Table, TableRow, TableCell, WidthType, BorderStyle, ShadingType, LevelFormat,
  TableOfContents, PageBreak, Footer, PageNumber, Header,
} = require("docx");

const ROOT = path.resolve(__dirname, "..", "..");
const FIG = path.join(__dirname, "figures");
const PLOTS = path.join(ROOT, "results", "plots");
const OUT = path.join(__dirname, "Akari_Project_Report.docx");

const FONT = "Calibri";
const CONTENT_W = 9026;           // A4 width 11906 - 2 x 1440 margins (DXA)
const GREY = "6B6B6B";

// ------------------------------------------------------------------ helpers
// Inline markup: **bold**, `code`
function runs(text, base = {}) {
  const out = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0, m;
  while ((m = re.exec(text))) {
    if (m.index > last) out.push(new TextRun({ text: text.slice(last, m.index), ...base }));
    const t = m[0];
    if (t.startsWith("**")) out.push(new TextRun({ text: t.slice(2, -2), bold: true, ...base }));
    else out.push(new TextRun({ text: t.slice(1, -1), font: "Consolas", size: 19, ...base }));
    last = m.index + t.length;
  }
  if (last < text.length) out.push(new TextRun({ text: text.slice(last), ...base }));
  return out;
}
const P = (text, opts = {}) => new Paragraph({ children: runs(text), spacing: { after: 100 }, ...opts });
const H1 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [new TextRun(t)] });
const H2 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [new TextRun(t)] });
const H3 = (t) => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [new TextRun(t)] });
const B = (text, level = 0) => new Paragraph({ numbering: { reference: "bullets", level }, children: runs(text), spacing: { after: 40 } });
let listNo = 0;                              // each numbered list restarts at 1
const newList = () => { listNo += 1; return []; };
const N = (text) => new Paragraph({ numbering: { reference: "numbers", level: 0, instance: listNo }, children: runs(text), spacing: { after: 40 } });
const guide = (text) => new Paragraph({ spacing: { after: 100 },
  children: [new TextRun({ text: `[${text}]`, italics: true, color: GREY })] });
const pageBreak = () => new Paragraph({ children: [new PageBreak()] });
const code = (lines) => lines.map((l, i) => new Paragraph({
  spacing: { after: 0, before: i === 0 ? 60 : 0, line: 240 },
  shading: { type: ShadingType.CLEAR, fill: "F4F4F4", color: "auto" },
  indent: { left: 200 },
  children: [new TextRun({ text: l || " ", font: "Consolas", size: 17 })],
})).concat([new Paragraph({ spacing: { after: 80 }, children: [] })]);

let figNo = 0, tabNo = 0;
const caption = (text) => new Paragraph({ alignment: AlignmentType.CENTER, spacing: { before: 60, after: 200 },
  children: [new TextRun({ text, italics: true, size: 18, color: "404040" })] });

function pngSize(file) {
  const b = fs.readFileSync(file);
  return { w: b.readUInt32BE(16), h: b.readUInt32BE(20) };
}
function figure(file, widthIn, text) {
  const { w, h } = pngSize(file);
  let wpx = widthIn * 96, hpx = wpx * h / w;
  const maxH = 8.3 * 96;                       // keep a figure on one page
  if (hpx > maxH) { wpx = wpx * maxH / hpx; hpx = maxH; }
  figNo += 1;
  return [
    new Paragraph({ alignment: AlignmentType.CENTER, keepNext: true, spacing: { before: 120 },
      children: [new ImageRun({ type: "png", data: fs.readFileSync(file),
        transformation: { width: Math.round(wpx), height: Math.round(hpx) },
        altText: { title: text, description: text, name: path.basename(file) } })] }),
    caption(`Figure ${figNo}: ${text}`),
  ];
}

const border = { style: BorderStyle.SINGLE, size: 4, color: "BFBFBF" };
const borders = { top: border, bottom: border, left: border, right: border };
function table(headers, rows, widths, text) {
  const total = widths.reduce((a, b) => a + b, 0);
  const scale = CONTENT_W / total;
  const w = widths.map((x) => Math.floor(x * scale));
  w[w.length - 1] += CONTENT_W - w.reduce((a, b) => a + b, 0);
  const cell = (t, i, head) => new TableCell({
    borders, width: { size: w[i], type: WidthType.DXA },
    shading: head ? { fill: "E8EEF5", type: ShadingType.CLEAR, color: "auto" } : undefined,
    margins: { top: 50, bottom: 50, left: 90, right: 90 },
    children: String(t).split("\n").map((line) => new Paragraph({
      spacing: { after: 0 }, children: runs(line, { size: 18, bold: head || undefined }) })),
  });
  const out = [];
  if (text) {
    tabNo += 1;
    out.push(new Paragraph({ keepNext: true, spacing: { before: 120, after: 60 },
      children: [new TextRun({ text: `Table ${tabNo}: ${text}`, italics: true, size: 18, color: "404040" })] }));
  }
  out.push(new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: w,
    rows: [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, i, true)) }),
      ...rows.map((r) => new TableRow({ children: r.map((c, i) => cell(c, i, false)) }))],
  }));
  out.push(new Paragraph({ spacing: { after: 120 }, children: [] }));
  return out;
}

// ------------------------------------------------------------- result data
function readCsv(file) {
  const [head, ...lines] = fs.readFileSync(file, "utf8").trim().split("\n");
  const keys = head.split(",");
  return lines.map((l) => Object.fromEntries(l.split(",").map((v, i) => [keys[i], v])));
}
const summary = readCsv(path.join(ROOT, "results", "summary.csv"));
const params = readCsv(path.join(ROOT, "results", "param_summary.csv"));
const fmtT = (s) => { s = Number(s); return s < 0.001 ? "<0.001" : s < 10 ? s.toFixed(3) : s.toFixed(1); };
const pct = (x) => `${Math.round(Number(x) * 100)}%`;
const LBL = { backtracking: "Backtracking", genetic: "GA", memetic: "MA" };
const puzzleOrder = [...new Set(summary.slice().sort((a, b) => a.white_cells - b.white_cells).map((r) => r.puzzle))];
const S = (p, a) => summary.find((r) => r.puzzle === p && r.algorithm === a);

// ----------------------------------------------------------------- content
const body = [];
const add = (...xs) => xs.flat().forEach((x) => body.push(x));

// Title page
add(
  new Paragraph({ spacing: { before: 1800, after: 120 }, alignment: AlignmentType.CENTER,
    children: [new TextRun({ text: "Akari (Light Up) Puzzle Solver", bold: true, size: 48 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 480 },
    children: [new TextRun({ text: "Backtracking Search, Genetic Algorithm and Memetic Algorithm", size: 28, color: "404040" })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 60 },
    children: [new TextRun({ text: "Artificial Intelligence (AI310 / CS361) — Project Report", size: 24 })] }),
  new Paragraph({ alignment: AlignmentType.CENTER, spacing: { after: 600 },
    children: [new TextRun({ text: "[Faculty / University]   ·   [Academic year]   ·   Supervised by: [Dr. / TA names]", italics: true, color: GREY })] }),
  ...table(["Name", "Student ID", "Level", "Department / Section", "Role and contribution"],
    [1, 2, 3, 4, 5].map((i) => [`[Member ${i}]`, "[ID]", "[Level]", "[Dept.]",
      "[e.g. Backtracking solver + tests; GA operators; MA repair; dashboard; experiments; report sections …]"]),
    [2.2, 1.4, 0.9, 1.6, 3.6], "Team members (all fields required by the course)"),
  guide("Add or remove rows to match the team. The role column must say who did what in each phase."),
  pageBreak(),
  new Paragraph({ children: [new TextRun({ text: "Contents", bold: true, size: 32 })], spacing: { after: 120 } }),
  new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }),
  guide("In Word: right-click the table of contents → Update Field, after any edit."),
  pageBreak(),
);

// 1. Introduction ----------------------------------------------------------
add(
  H1("1. Introduction and Project Overview"),
  H2("1.1 Problem"),
  P("**Akari** (Light Up) is a logic puzzle on a grid of white and black cells. The player places light bulbs on white cells so that four rules hold at the same time:"),
  newList(),
  N("**Illumination:** every white cell is lit."),
  N("**Propagation:** a bulb lights its row and column until a black cell or the border."),
  N("**No conflicts:** no bulb is lit by another bulb (at most one bulb per unblocked row/column run)."),
  N("**Numbers:** a black cell numbered 0–4 has exactly that many bulbs on its four orthogonal neighbours."),
  P("Deciding whether an Akari instance has a solution is NP-complete [1], so no known algorithm solves every instance in polynomial time. This makes it a compact, well-defined Constraint Satisfaction Problem (CSP) for comparing search strategies."),
  H2("1.2 Objective and importance"),
  P("The project solves the **same puzzles** with three AI approaches and compares them under equal conditions: systematic search (**Backtracking**), evolutionary optimisation (**Genetic Algorithm**, GA) and evolutionary optimisation with deterministic local search (**Memetic Algorithm**, MA). The aim is to measure, not assume, how completeness, speed and solution quality trade off on a constraint problem."),
  H2("1.3 Main functionalities"),
  B("Load a puzzle from a text file, or generate a random solvable puzzle of any size (3–30 rows/columns)."),
  B("Solve it with Backtracking, the GA or the MA; every result is checked by one shared validator."),
  B("Web dashboard: run one algorithm or compare two side by side, tune parameters, pause/resume/stop, replay the solve step by step on a time axis, keep a session history."),
  B("Command-line interface: list algorithms, run one, export the solution as PNG, generate puzzles."),
  B("Experiment scripts that run all algorithms on a fixed test set and produce CSV tables and plots."),
  H2("1.4 Similar applications"),
  ...table(["Application", "Similarity", "Difference from this project"], [
    ["Simon Tatham's Portable Puzzle Collection — “Light Up”", "Generates Akari puzzles and includes a solver.", "Its solver is a deduction engine for one fixed method; no GA/MA, no comparison or step replay."],
    ["SAT / CSP / ILP solver encodings of Akari", "Solve Akari exactly as a constraint problem, like our Backtracking.", "Rely on general-purpose solver libraries; we implement every algorithm ourselves and compare paradigms."],
    ["GA / metaheuristic solvers for logic puzzles (e.g. Sudoku)", "Same chromosome + penalty-fitness idea as our GA/MA.", "Different puzzle; usually one algorithm, not a three-way comparison on equal inputs."],
  ], [2.4, 2.6, 3.4], "Similar applications"),
  guide("Check each row against its source and cite it in Section 8."),
  pageBreak(),
);

// 2. Literature review -------------------------------------------------------
const paper = (ref, topic, method, results, relevance) => table(["Item", "Content"], [
  ["Reference", ref], ["Topic", topic], ["Method", method],
  ["Main results", results], ["Relevance to our project", relevance],
], [1.8, 7.2]);
add(
  H1("2. Literature Review"),
  H2("2.1 Overview"),
  P("The six reviewed works cover the three areas this project builds on. Three of them study **Akari itself**: how hard it is in theory [1], [9] and how well exact solvers do in practice [7]. One applies **heuristic search and machine learning** to Akari [8]. The last two are recent surveys of the two evolutionary methods we implemented: **genetic algorithms** [10] and **memetic algorithms** [11]. Together they explain why an exact search cannot be fast on every instance. They also give the design patterns we followed for the GA and the MA: penalty fitness, problem-specific local search and deterministic preprocessing."),

  H2("2.2 Paper 1: Light Up is NP-complete"),
  ...paper(
    "[1] B. McPhail, “Light Up is NP-complete,” unpublished manuscript, Feb. 2005.",
    "The decision problem “does this Light Up puzzle have a solution?”.",
    "Light Up is in NP because a bulb placement is easy to check. NP-hardness is shown with a polynomial-time reduction from Circuit-SAT. Light Up gadgets built from numbered black cells simulate a wire (two possible bulb positions = true/false), a corner, a branch/NOT gate and an OR/XNOR gate. A wire crossing is built from XOR gates, and the output wire is capped with a 0 so that it must be true.",
    "Light Up is NP-complete: a Boolean circuit is satisfiable if and only if the constructed puzzle has a solution. Worked example: the formula ¬x ∨ ((x ∧ y) ∨ z) embedded as a puzzle.",
    "This result is why we use heuristic methods at all. No known algorithm solves every instance in polynomial time (assuming P ≠ NP), so Backtracking must be exponential in the worst case. That is what our experiments show as puzzle size grows (Section 5). It also justifies the validator design: checking a solution is cheap, and finding one is hard."),

  H2("2.3 Paper 2: Analysis of Akari"),
  ...paper(
    "[7] B. Pulles, “Analysis of Akari,” B.Sc. thesis, Computing Science, Radboud University, Nijmegen, Jan. 2021. Supervisor: H. Zantema.",
    "How far the Akari rules can be loosened while the puzzle stays NP-complete, and how fast Akari can be solved and generated in practice.",
    "Theory: six variants, each allowing only one kind of clue (none, or only 0, 1, 2, 3 or 4), studied by Circuit-SAT reductions with gadgets that were checked mechanically. Practice: three solvers. (a) A **trivial solver** that only makes sure deductions: neighbours of a 0 cannot hold a bulb, and a number n with exactly n free neighbours fills all of them. (b) A **SAT encoding** solved with Z3. Its constraints say every number has exactly n adjacent bulbs, every cell is seen by at least one bulb, and every row/column segment between walls holds at most one bulb. (c) A **depth-first backtracking** solver that uses (a) as preprocessing and tries cells next to numbers first. The thesis also gives a generator for puzzles with exactly one solution.",
    "Variants with only 1s, only 2s or only 3s are NP-complete. Variants with no numbers or only 4s are in P (place bulbs greedily on dark cells). The variant with only 0s was left open. Z3 solves a 14×14 puzzle in about 0.1 s and a 40×40 in under 1 s. The unoptimised backtracking solver needs seconds to minutes for a 14×14, and the two solvers perform about the same on 7×7. Generating a unique 40×40 puzzle took about 5 minutes.",
    "This is the closest work to ours. Its trivial solver uses the same rules as our MA **deduction** step. Its segment-based constraints match our validator and our GA conflict penalty. Its finding that backtracking gets slow at 14×14 agrees with our results. It also suggests the improvements listed in Section 7.4: order cells next to numbers first and use deduction as preprocessing for Backtracking. Unlike Pulles, our generator does not check uniqueness. Our generator also places a random valid bulb layout first and then reads the numbers off it, which is the same idea as his “solve and place numbers on all walls” step."),

  H2("2.4 Paper 3: Shedding some light on Light Up with Artificial Intelligence"),
  ...paper(
    "[8] L. Sun, J. Browning and R. Perera, “Shedding some light on Light Up with Artificial Intelligence,” arXiv preprint arXiv:2107.10429, Jul. 2021.",
    "Solving Light Up with modern AI methods. The authors note that evolutionary algorithms are the most common approach in earlier work.",
    "Two kinds of method are compared. Local search: hill climbing (HC) and simulated annealing (SA) with the actions add bulb and remove bulb, optionally also move bulb. Their fitness is the percentage of lit cells, with penalties for bulbs that see each other and for wrong numbers. Learning: a feed-forward network and a CNN trained on 7×7 boards produced by HC/SA (5,000–10,000 boards). Baselines are vanilla HC and an evolutionary algorithm with optimised initialisation. The evaluation used 30 boards, 30 runs of 100,000 evaluations each, and t-/F-tests.",
    "SA reached 100% accuracy on 30 unique boards and beat HC, the evolutionary baseline and both networks. Adding the move action improved HC and SA (p = 4.11×10⁻⁸). The networks reached low accuracy, over-fitted, and failed to learn that bulbs are the source of light. Generating training data took days. One 10×10 example has a search space of about 2⁷⁵ ≈ 3.8×10²².",
    "This paper supports our main finding: on Akari, local search that edits single bulbs does better than plain evolution. The MA's repair (add, remove and keep-one moves) plays the role SA plays there. Our GA fitness follows the same idea of penalising violations, with explicit weights (5 missing, 3 extra, 1 per extra bulb in a segment, 1 per unlit cell). Their weak neural-network results are one reason we did not consider learning-based solvers."),

  H2("2.5 Paper 4: Light Up Variants are NP-Complete"),
  ...paper(
    "[9] A. Uejima, S. Masuda and T. Yamamoto, “Light Up Variants are NP-Complete,” IEICE Transactions on Information and Systems, vol. E109.D, no. 3, pp. 365–373, 2026, doi: 10.1587/transinf.2025FCP0003.",
    "A new Light Up variant inspired by the n-Queens problem. Light travels in eight directions, including diagonals, and clue numbers are limited to 0, 1 and 2.",
    "Complexity analysis by reduction from Circuit-SAT, for the restricted versions of the variant (only 0s, only 1s, only 2s).",
    "All restricted versions are NP-complete except the one where the clues are exactly 2 (per the abstract).",
    "This paper shows that Akari's hardness is robust: even with more light directions and fewer kinds of clue, the problem stays NP-complete. A different illumination rule would only change our validator and the cells a bulb lights; the search algorithms would stay the same. That is the reason rules live in one module (`src/validator.py`)."),

  H2("2.6 Paper 5: A review on genetic algorithm: past, present, and future"),
  ...paper(
    "[10] S. Katoch, S. S. Chauhan and V. Kumar, “A review on genetic algorithm: past, present, and future,” Multimedia Tools and Applications, vol. 80, pp. 8091–8126, 2021, doi: 10.1007/s11042-020-10139-6.",
    "Recent advances in genetic algorithms: the main GA components (chromosome encoding, fitness, selection, crossover, mutation), well-known GA variants, and applications.",
    "A literature review that follows the PRISMA guidelines (30 papers selected after four screening rounds). It describes each operator and variant with its advantages and disadvantages.",
    "The review summarises the strengths and weaknesses of the standard operators and GA variants, including hybrid GAs. It names future directions for genetic operators, fitness functions and hybrid algorithms, and GA weaknesses such as premature convergence and sensitivity to parameters.",
    "This review is our reference for the GA design choices in Section 3: binary chromosome over white cells, penalty fitness, tournament selection, block crossover, add/remove mutation and elitism. The weaknesses it lists match what we measured. Our GA stalls a few violations from a solution, and it needed larger parameters (population 150, 1,500 generations). The review's point that hybrid GAs are a key research direction is what our MA puts into practice."),

  H2("2.7 Paper 6: Harnessing memetic algorithms: a practical guide"),
  ...paper(
    "[11] C. Cotta, “Harnessing memetic algorithms: a practical guide,” TOP, vol. 33, no. 2, pp. 327–356, 2025, doi: 10.1007/s11750-024-00694-8.",
    "A tutorial on memetic algorithms (MAs): population-based search combined with problem-specific knowledge and local improvement, and how to apply them to an optimisation problem.",
    "The paper explains step by step how to design each part of an MA for a given problem. It then works through a full case study on a constrained combinatorial problem, aircraft landing scheduling, and ends with advanced topics and research directions.",
    "The guide gives a practical design procedure rather than a single new algorithm. Its main message is that MAs succeed by **exploiting problem knowledge** in their components, for example the representation, the operators and the local search, and that handling constraints is a central design decision.",
    "Our MA follows this recipe. It reuses the GA loop (`evolve(improve=...)`) and adds two problem-specific parts: **deduction**, which fixes cells that must or must not hold a bulb, and **deterministic repair**, a local search that never makes an individual worse. Like the aircraft-landing case, Akari is a constrained combinatorial problem, so we handle constraints by repair, not by penalties alone. Our result that the MA solved 100% of runs while the same GA loop without these parts solved 12.5% is the effect the guide describes."),

  H2("2.8 Summary and comparison"),
  ...table(["Paper", "Problem", "Algorithm(s)", "Key result", "Used in our project as"], [
    ["[1] McPhail 2005", "Akari decision problem", "Circuit-SAT reduction", "Akari is NP-complete", "Motivation; expected exponential Backtracking"],
    ["[7] Pulles 2021", "Akari variants; solving; generation", "Reductions; deduction; SAT (Z3); backtracking", "1/2/3-only variants NP-complete; SAT ≫ backtracking at 14×14", "MA deduction rules; segment constraint; future Backtracking ordering"],
    ["[8] Sun et al. 2021", "Solving Akari with AI", "HC, SA, EA, FNN, CNN", "SA 100% on 30 boards; networks weak", "Local search beats plain evolution; penalty fitness"],
    ["[9] Uejima et al. 2026", "8-direction Akari variant", "Circuit-SAT reduction", "Variants NP-complete (except clue exactly 2)", "Hardness is robust; rules isolated in validator"],
    ["[10] Katoch et al. 2021", "GA theory and practice", "Systematic review", "Operators, variants, open issues", "GA operator choices; explains GA stagnation"],
    ["[11] Cotta 2025", "Applying MAs", "Tutorial + case study", "Design recipe for MAs", "MA = GA + deduction + repair"],
  ], [1.2, 1.6, 1.8, 2.2, 2.4], "Comparison of the reviewed papers"),
  P("**Gap addressed.** The Akari literature is either theoretical [1], [7], [9] or compares one family of methods: exact solvers in [7], local search and neural networks in [8]. None of these works runs exact backtracking, a plain GA and a memetic algorithm on the **same instances** with **one shared validator** and equal measurement. This project does that comparison. It also tests the claims of [10] and [11] on Akari: a plain GA stagnates, and adding problem knowledge to it (an MA) fixes that."),
  pageBreak(),
);

// 3. Proposed solution -------------------------------------------------------
add(
  H1("3. Proposed Solution and System Design"),
  H2("3.1 Solution overview"),
  P("A Python 3 application (NumPy, Pandas, Matplotlib; no optimisation libraries) in which three solvers share **one board representation and one validator**. A runner times each solve and validates its result, so all algorithms are judged identically. A recorder captures intermediate states for the dashboard replay and is also the pause/stop checkpoint."),
  ...figure(path.join(FIG, "block.png"), 6.3, "Block diagram: data flow from input to results"),
  H2("3.2 Inputs"),
  B("**Puzzle file** (`puzzles/*.txt`): one grid row per line; `.` white, `X` black, `0`–`4` numbered black; `#` comment lines."),
  B("**Or generated puzzle:** rows, columns (3–30), black-cell %, numbered-cell %, optional seed."),
  B("**Algorithm and parameters**, e.g. `seed=1 population_size=30 repair_rounds=5`; every parameter has a default."),
  P("The board loader rejects invalid input (unknown symbols, ragged rows, empty grid) before any algorithm runs."),
  H2("3.3 Outputs"),
  B("Final board: bulbs, lit cells, and any violating cells highlighted."),
  B("Validity (solved / not solved) and the list of violations: unlit cells, conflicting bulb pairs, wrong numbers."),
  B("Execution time, iterations (search nodes or generations), fitness (GA/MA) and algorithm statistics (pruned branches, backtracks, forced cells …)."),
  B("Step-by-step replay frames (dashboard), PNG image (CLI), CSV tables and plots (experiments)."),
  H2("3.4 Problem representation"),
  P("A puzzle state is a NumPy `int8` matrix with one code per cell. All three algorithms read and write this same encoding:"),
  ...table(["Code", "Meaning"], [
    ["0 … 4", "Numbered black cell (required adjacent bulbs)"], ["−1", "Black cell without number"],
    ["−2", "White cell, empty and unlit"], ["−3", "White cell, lit"], ["−4", "White cell with a bulb"],
  ], [1.2, 6], "Cell encoding"),
  P("The `Board` precomputes, once per puzzle: the white cells in row-major order, every **segment** (a maximal run of white cells in a row or column), the cells **visible** from each cell, and the white neighbours of each number. Bulbs are changed only through `place_bulb` / `remove_bulb`, which keep the lit cells consistent. The GA/MA chromosome is a binary vector with **one gene per white cell** (1 = bulb), converted to and from the state matrix by the board."),
  H2("3.5 Constraints"),
  ...table(["Rule", "Checked by (src/validator.py)", "Counted as violation"], [
    ["1 Illumination", "`unlit_cells`", "1 per unlit white cell"],
    ["2 Propagation", "precomputed `visible` / segments", "(defines rules 1 and 3)"],
    ["3 No conflicts", "`bulb_conflicts`, `overloaded_segments`", "1 per pair of bulbs that see each other"],
    ["4 Numbers", "`number_violations`", "|actual − required| per numbered cell"],
  ], [1.6, 3.2, 3.2], "Akari rules and where they are enforced"),
  P("`validate(board, state)` returns all violations; a state is a solution only when the total is 0. The validator is the single source of truth: no algorithm decides its own validity."),
  H2("3.6 System components"),
  ...table(["Component", "Responsibility"], [
    ["`board.py`", "Parse/validate input; cell sets, segments, visibility; bulb placement; chromosome ⇄ state."],
    ["`validator.py`", "All rule checks, full validation report, and partial-state checks used for pruning."],
    ["`registry.py`", "`@register` decorator: algorithms are discovered by key, name and category."],
    ["`backtracking.py`, `genetic_algorithm.py`, `memetic_algorithm.py`", "The three solvers; the MA reuses the GA loop."],
    ["`recorder.py`", "Snapshots for the replay; pause/resume/stop checkpoint (`RunControl`)."],
    ["`runner.py`", "Times one run, validates the final state, returns a `RunResult`."],
    ["`generator.py`", "Random puzzles that are solvable by construction."],
    ["`dashboard/`, `main.py`", "Web UI (standard-library HTTP server + JavaScript) and CLI."],
    ["`experiments/`", "Comparison runs (CSV) and result tables/plots."],
  ], [3.2, 5.8], "Main components"),
  ...figure(path.join(FIG, "usecase.png"), 3.0, "Use-case diagram"),
  ...figure(path.join(FIG, "classes.png"), 5.8, "Class / module diagram of the core"),
  H2("3.7 Test instances (dataset)"),
  P("Puzzles need no training data, but the solvers must work on many inputs. The test set has 8 instances of two sizes:"),
  B("**puzzle_01** (10×10, 76 white cells): the puzzle from the assignment sheet, with a known reference solution."),
  B("**puzzle_02** (14×14, 146 white cells): generated, symmetric walls."),
  B("**6 generated puzzles**: 10×10 and 14×14, three generator seeds each (20% black cells, 60% of them numbered)."),
  P("The generator first places a random valid bulb layout (bulbs only on dark cells until everything is lit), then writes the true count into a random share of the black cells. Every generated puzzle is therefore solvable; uniqueness is not required, so results are checked with the validator, not against one stored answer."),
  pageBreak(),
);

// 4. Algorithms ----------------------------------------------------------------
add(
  H1("4. Implemented AI Algorithms"),
  H2("4.1 Backtracking search"),
  P("**State:** the board matrix, modified in place and undone on return (never copied). **Variables:** white cells in row-major order; **values:** bulb / no bulb."),
  B("**Skip lit cells:** a lit cell can never hold a bulb (the bulb would see another), so it is not a choice point. This removes most of the tree."),
  B("**Branch 1 – bulb:** place a bulb (lights its row and column), then check only the numbered cells next to the bulb and the newly lit cells."),
  B("**Branch 2 – no bulb:** mark the cell “blocked” (decided, no longer a free slot for its numbers) and check its numbered neighbours."),
  B("**Pruning (forward check):** a number N is dead if `placed(N) > need(N)` or `placed(N) + open(N) < need(N)`, where open = neighbours still empty and not blocked. A dead branch is cut immediately (`validator.broken_number_near`)."),
  B("**Leaf:** when every cell is decided, the validator checks that all cells are lit; otherwise the search backtracks."),
  B("**Termination:** first solution found, or the whole tree exhausted (“no solution exists”). Optional `max_nodes` budget."),
  P("**Complexity:** worst case O(2^w) nodes for w white cells; each node costs O(row + column length). Pruning reduces the nodes visited, not the worst case. **Parameters:** none required; `max_nodes` only for experiments. The method is **complete**: it always finds a solution if one exists."),
  ...figure(path.join(FIG, "flow_bt.png"), 4.4, "Backtracking flowchart"),
  H2("4.2 Genetic Algorithm"),
  P("**Chromosome:** binary vector, one gene per white cell (1 = bulb); black cells are not represented. **Fitness** (penalty, lower is better, 0 ⇔ valid solution — verified by tests against the validator):"),
  ...code(["fitness = 5 × (missing bulbs at numbers) + 3 × (extra bulbs at numbers)",
    "        + Σ over segments with k > 1 bulbs of (k − 1)        # conflicts",
    "        + 1 × (unlit white cells)"]),
  P("The weights are the team's choice: number errors are weighted highest because a wrong number cannot be fixed by lighting alone and constrains its neighbourhood; a missing bulb (5) is penalised more than an extra one (3) because the GA tends to remove bulbs; conflicts are counted per segment so three bulbs in one run cost 2, not 3 pairs."),
  B("**Initialization:** `population_size` random chromosomes, each gene 1 with probability 5% (sparse start)."),
  B("**Selection:** tournament of 3: pick 3 individuals at random, the fittest becomes a parent."),
  B("**Crossover (rate 1.0):** block crossover swaps a random rectangle of the grid between the two parents, so bulbs that are close on the board (and interact) stay together. Uniform crossover is available as an option."),
  B("**Mutation:** per gene, a bulb is removed with probability 2% and an empty cell gets a bulb with 0.5%."),
  B("**Elitism:** the 2 best individuals are copied unchanged, so the best fitness never gets worse."),
  B("**Termination:** fitness 0 (solved) or `max_generations` (1500)."),
  ...table(["Parameter", "Value", "Reason"], [
    ["population_size", "150", "Diversity for a long run; tuned up from 50 (§6.3)."],
    ["max_generations", "1500", "Budget; with the lower mutation rates the GA keeps improving for longer (tuned up from 500, §6.3)."],
    ["init_bulb_rate", "0.05", "Solutions have about 25% bulbs; starting sparse avoids many conflicts."],
    ["add / remove rate", "0.005 / 0.02", "Bulb density settles at add/(add+remove) = 20%, close to the ≈ 25% of a solution; with add = 0.20 it settles at 80% and fitness stays near 28 (measured). Tuned down from 0.01 / 0.05 (§6.3)."],
    ["tournament_size", "3", "Moderate selection pressure, keeps diversity."],
    ["elite_count", "2", "Never loses the best individual."],
    ["crossover", "block", "Keeps spatially related genes together."],
  ], [2, 1.3, 5.7], "GA parameters"),
  ...figure(path.join(FIG, "flow_ga.png"), 3.9, "Genetic Algorithm flowchart"),
  H2("4.3 Memetic Algorithm"),
  P("The MA runs the **same GA loop** (same chromosome, fitness, selection, crossover, mutation, elitism) and adds two deterministic components that the GA does not have."),
  H3("A. Deduction (once, before evolution)"),
  P("Sure facts derived from the puzzle alone, repeated until nothing changes: neighbours of a 0 are **forbidden**; a number with exactly as many free neighbours as its value has all of them **forced**; a satisfied number forbids its other neighbours; every cell seen by a forced bulb is forbidden; a cell whose whole row/column view is forbidden must hold a bulb itself. Every initial individual starts with the forced bulbs. On puzzle_01: 7 forced bulbs, 42 forbidden cells (checked against the reference solution)."),
  H3("B. Repair = local search (every individual, every generation)"),
  newList(),
  N("**Fixed cells:** put bulbs on forced cells, clear forbidden cells."),
  N("**Conflict repair:** in each segment with several bulbs keep one (forced first, then the one supporting most numbers) and remove the rest."),
  N("**Illumination repair:** for each dark cell, choose among the cells that can light it without a conflict the one that helps most unsatisfied numbers, then lights most dark cells; avoid over-filling a number."),
  N("**Number repair:** remove extra bulbs (the one whose removal leaves fewest dark cells, then re-light), add missing bulbs (the neighbour with fewest conflicts)."),
  P("The four steps repeat while fitness improves (at most `repair_rounds` = 5). The best state seen is kept, so repair **never makes an individual worse**: it is a true local improvement, not a disguised mutation. Defaults differ from the GA: `population_size` 30 (repair compensates for a smaller population) and no generation limit (runs until solved or stopped)."),
  ...figure(path.join(FIG, "flow_ma.png"), 4.3, "Memetic Algorithm flowchart (repair = local search)"),
  H2("4.4 Correctness"),
  B("One validator for everything; the runner validates every returned state, so an algorithm cannot report a wrong “solved”."),
  B("72 unit tests: board parsing, each rule, fitness = 0 ⇔ validator accepts, GA operators, repair never worsens, deduction agrees with the reference solution, every algorithm solves puzzle_01 and puzzle_02, generator output is always solvable, pause/stop."),
  B("Runs are reproducible: GA/MA take a `seed`; the seed is reported with every result."),
  H2("4.5 Efficiency improvements"),
  B("Visibility, segments and neighbour lists are precomputed once per board."),
  B("Backtracking checks only numbers next to changed cells, mutates one state in place, and skips lit cells."),
  B("GA: block crossover and a balanced mutation rate (measured); elitism."),
  B("MA: deduction fixes cells before the search; repair is greedy and bounded (`repair_rounds`)."),
  B("Experiments use a no-op recorder so timing measures only the algorithm; the replay recorder caps memory at 2000 frames."),
  pageBreak(),
);

// 5. Experiments -----------------------------------------------------------------
const btRows = puzzleOrder.map((p) => {
  const bt = S(p, "backtracking"), ga = S(p, "genetic"), ma = S(p, "memetic");
  return [p.replace("gen_", ""), `${bt.size} / ${bt.white_cells}`,
    `${bt.success_rate === "1.0" ? "✓" : "✗"} ${fmtT(bt.time_median_s)} s\n${Number(bt.iter_median).toLocaleString("en")} nodes`,
    `${pct(ga.success_rate)} · ${fmtT(ga.time_median_s)} s\nviol. ${Number(ga.violations_mean).toFixed(1)}`,
    `${pct(ma.success_rate)} · ${fmtT(ma.time_median_s)} s\n${Number(ma.iter_median)} gen. (max ${ma.iter_max})`];
});
const paramRows = params.map((r) => [LBL[r.algorithm], r.param, r.value, pct(r.success_rate),
  fmtT(r.time_median_s), Number(r.generations_median).toFixed(0), Number(r.violations_mean).toFixed(1)]);

add(
  H1("5. Experiments and Results"),
  H2("5.1 Setup"),
  B(`**Instances:** the 8 puzzles of §3.7 (${Math.min(...summary.map((r) => +r.white_cells))}–${Math.max(...summary.map((r) => +r.white_cells))} white cells).`),
  B("**Runs:** Backtracking is deterministic: 1 run per puzzle. GA and MA: 10 runs per puzzle, seeds 1–10 (the same seeds for both)."),
  B("**Budgets:** Backtracking 1,000,000 nodes; MA 1000 generations. The GA ran with its defaults at the time: population 50, add / remove 1% / 5%, 500 generations; the current defaults in Table 7 were tuned after these experiments (§6.3). Other parameters as in Table 7 and §4.3."),
  B("**Measures:** solved (validator), wall-clock time of the solve call, iterations (nodes / generations), fitness evaluations, violations left in the returned state."),
  B("**Equal conditions:** same Board object and validator for all, no recording during timing, one process, sequential runs."),
  B("**Machine:** AMD Ryzen 5 4500U, 8 GB RAM, Linux, Python 3.14, NumPy 2.5."),
  B("**Reproduce:** `python -m experiments.comparison` then `python -m experiments.results` (raw data in `results/runs.csv`)."),
  H2("5.2 Results per algorithm"),
  ...table(["Puzzle", "Size / white", "Backtracking", "GA (10 runs)", "MA (10 runs)"], btRows,
    [1.4, 1.3, 2.1, 2.1, 2.3],
    "Results per puzzle. Times are medians. GA: % solved, mean violations left. MA: % solved, median and max generations"),
  ...figure(path.join(PLOTS, "time_per_puzzle.png"), 6.0, "Median execution time per puzzle (log scale)"),
  ...figure(path.join(PLOTS, "success_rate.png"), 6.0, "Success rate per puzzle"),
  ...figure(path.join(PLOTS, "convergence.png"), 6.2, "Convergence of the best fitness, GA vs MA (10 seeds each)"),
  ...figure(path.join(PLOTS, "ga_violations.png"), 6.0, "Solution quality of the GA: violations left in its best individual"),
  ...figure(path.join(PLOTS, "bt_nodes.png"), 5.6, "Backtracking search nodes vs puzzle size"),
  H2("5.3 Comparison"),
  ...table(["Criterion", "Backtracking", "GA", "MA"], [
    ["Instances / runs solved", "7 / 8 puzzles", "10 / 80 runs (12.5%)", "80 / 80 runs (100%)"],
    ["Median time per run (all puzzles)", "0.091 s", "5.10 s", "0.070 s"],
    ["Worst time", "63.6 s (budget hit, unsolved)", "6.9 s (budget hit)", "7.9 s (solved)"],
    ["Mean violations left", "1.5 (12 on the unsolved puzzle)", "4.4", "0"],
    ["Effort (median)", "91 nodes … 1,000,000 nodes", "25,050 fitness evaluations", "30 fitness evaluations"],
    ["Complete (proves no solution)?", "Yes", "No", "No"],
    ["Deterministic?", "Yes", "No (seeded)", "No (seeded); repair is deterministic"],
  ], [2.6, 2.3, 2.0, 2.1], "Overall comparison on the 8 test puzzles (GA/MA: 10 seeds each)"),
  H2("5.4 Parameter study (puzzle_01, 10 seeds per setting)"),
  ...table(["Alg.", "Parameter", "Value", "Solved", "Median time (s)", "Median gen.", "Mean viol."], paramRows,
    [0.8, 1.8, 1.0, 1.0, 1.5, 1.3, 1.3], "Effect of parameters (other parameters at their defaults)"),
  ...figure(path.join(PLOTS, "puzzle_01.png"), 5.0, "puzzle_01 and the solution returned by the MA (validated)"),
  pageBreak(),
);

add(
  H1("6. Analysis and Discussion"),
  H2("6.1 Which algorithm performed best, and why"),
  P("**The MA was best overall:** it solved all 80 runs, with a median of 0.07 s and 30 fitness evaluations, and it was the fastest on every puzzle with more than 100 white cells. Its strength comes from the two components the GA lacks. **Deduction** fixes cells for sure before the search starts (puzzle_02: 9 forced bulbs, 57 forbidden cells out of 146). **Repair** turns every random individual into an almost-valid one. As a result, 47 of the 80 MA runs were already solved in generation 0, by repair alone."),
  P("**Backtracking was fastest on small puzzles** (about 1–10 ms on 10×10, faster than the MA) and is the only complete method. Its cost, however, depends on the puzzle's **structure**, not only its size. Two 14×14 puzzles of similar size needed 7,678 and 158,239 nodes, and a third was not solved within 1,000,000 nodes (63.6 s). An early wrong choice in row-major order is discovered only many rows later, so the search goes back a long way and repeats work (617,483 backtracks on that puzzle). This is the exponential worst case O(2^w) showing in practice."),
  P("**The plain GA was the weakest.** It solved only 10 of 80 runs, all on two 10×10 puzzles, and none of the 14×14 puzzles. It always took the full 500 generations unless solved (2–7 s). The convergence curves (Figure 9) show why: fitness falls quickly in the first ~30 generations and then stalls a few penalty points from 0 (median 2.9 violations on puzzle_01, 10.1 on puzzle_02). The last violations need coordinated changes, such as moving a bulb while keeping a number satisfied. Random mutation rarely makes those changes, and the MA's targeted repair makes them directly."),
  H2("6.2 Time and solution quality"),
  B("Time: MA ≈ Backtracking on small puzzles; on larger ones the MA was 10–1000× faster (puzzle_02: 0.13 s vs 1.37 s; 14×14_s3: 0.05 s vs 63.6 s unsolved)."),
  B("Quality: Backtracking and the MA return valid solutions (0 violations) whenever they finish. The GA returns an approximate answer, and its quality gets worse with size (Figure 10)."),
  B("Variance: the GA and Backtracking are steady per puzzle; the MA has rare slow runs. On 14×14_s1 one seed took 215 generations (7.9 s), the only puzzle with **0 forced cells**, where deduction gives repair no anchor."),
  H2("6.3 Effect of parameters and heuristics"),
  B("**GA population:** 25 → 50 → 100 lowered the violations left (4.6 → 2.9 → 2.8) but doubled the time each step and solved none. Within 500 generations, more than 50 individuals buy little. A later tuning run with a longer budget (puzzle_01 and two generated 10×10 puzzles, 5 seeds each) set the current defaults: population 150, add / remove 0.5% / 2% and 1500 generations solved 4 of 15 runs, against 2 of 15 for the old 50 / 1% / 5% / 500, at about 35 s per run instead of 4 s. Going further (200 / 0.3% / 1% / 2000) also solved 4 of 15, but none on puzzle_01: with too little mutation the population loses diversity."),
  B("**GA mutation (add_rate):** 0.01 was best (2.9 violations). At 0.05 bulb density rises and conflicts grow (5.6); at 0.005 the GA cannot add the bulbs it needs (3.8). All three used remove_rate 5%; lowering both rates together (0.5% / 2%) keeps the density and worked better in the tuning run above. This matches the density argument in §4.2."),
  B("**GA crossover:** block was slightly better than uniform (2.9 vs 3.5 violations), as expected when neighbouring genes interact."),
  B("**MA population:** 10 was too small (median 44 generations, 0.23 s); 30 was fastest (4 generations, 0.085 s); 60 needed fewer generations but cost more per generation (0.14 s)."),
  B("**MA repair_rounds:** 1, 3 and 5 all solved every run in similar times (0.073–0.085 s). One round already does most of the work; extra rounds are a cheap safety net."),
  B("**Fitness weights** (5/3/1): kept as the team's design; the parameter study did not vary them (see future work)."),
  H2("6.4 Strengths and weaknesses"),
  ...table(["", "Strengths", "Weaknesses"], [
    ["Backtracking", "Complete; exact; no parameters; fastest on small puzzles.", "Exponential worst case; very sensitive to cell order and structure; no partial answer if stopped early."],
    ["GA", "Simple; always returns a best-so-far answer; anytime.", "Rarely reaches 0 violations; needs tuning; slow (many evaluations)."],
    ["MA", "Solved every run; fastest on medium puzzles; repair never makes an individual worse.", "Not complete (cannot prove “no solution”); occasional slow runs when deduction finds nothing; more code (deduction + repair)."],
  ], [1.4, 3.8, 3.8], "Strengths and weaknesses"),
  H2("6.5 Difficult cases"),
  B("Puzzles where the walls cut few segments and early choices interact with far-away numbers: Backtracking backtracks a long way (14×14_s3)."),
  B("Puzzles with few or no forced cells: the MA depends more on evolution (14×14_s1)."),
  B("Larger boards: in a single preliminary 20×20 trial (not part of the test set, to keep run time reasonable), Backtracking stopped at its 2,000,000-node budget after 42 s, while the MA solved the same puzzle in 0.12 s."),
  pageBreak(),

  H1("7. Conclusion and Future Work"),
  H2("7.1 Conclusions"),
  B("All three required algorithms were implemented from scratch on one shared board and validator, and they were compared on the same 8 puzzles under equal conditions."),
  B("The **Memetic Algorithm** solved 100% of runs and was the fastest on medium puzzles. Problem-specific deduction and deterministic repair make the difference: the same GA loop without them solved 12.5%."),
  B("**Backtracking** is exact and the best choice for small puzzles, but its run time grows exponentially and unpredictably with size."),
  B("The **GA** gets close but rarely reaches a valid solution without local search."),
  H2("7.2 Project goals"),
  P("All goals were met: a common representation, a central validator, three working solvers, visualisation (dashboard with step-by-step replay and side-by-side comparison, plus PNG export), and a measured comparison with tables and plots."),
  H2("7.3 Limitations"),
  B("Tested up to 14×14 (165 white cells); larger puzzles were not part of the experiments."),
  B("Generated puzzles may have several solutions; difficulty depends on generator settings, not on a human difficulty rating."),
  B("Only one Backtracking variant (row-major order); the GA fitness weights were not tuned."),
  H2("7.4 Future work"),
  B("Backtracking with better variable ordering (most-constrained cell first, MRV) and the MA's deduction as preprocessing, then measure node savings."),
  B("Tune the fitness weights and test adaptive mutation for the GA."),
  B("Larger benchmark (20×20 and above, published puzzle sets) with time limits."),
  B("Check uniqueness of generated puzzles and rate their difficulty."),
  pageBreak(),

  H1("8. References"),
  guide("Use one citation style throughout (e.g. IEEE). Check every entry; [7]–[11] are the papers reviewed in Section 2 ([1] is also reviewed there)."),
  newList(),
  N("B. McPhail, “Light Up is NP-complete,” unpublished manuscript, Feb. 2005."),
  N("P. Moscato, “On Evolution, Search, Optimization, Genetic Algorithms and Martial Arts: Towards Memetic Algorithms,” Caltech Concurrent Computation Program, C3P Report 826, 1989."),
  N("J. H. Holland, Adaptation in Natural and Artificial Systems. University of Michigan Press, 1975."),
  N("D. E. Goldberg, Genetic Algorithms in Search, Optimization, and Machine Learning. Addison-Wesley, 1989."),
  N("S. Russell and P. Norvig, Artificial Intelligence: A Modern Approach, 4th ed. Pearson, 2020 (Ch. 6, Constraint Satisfaction Problems)."),
  N("S. Tatham, “Simon Tatham's Portable Puzzle Collection — Light Up.” [Online]. Available: https://www.chiark.greenend.org.uk/~sgtatham/puzzles/"),
  N("B. Pulles, “Analysis of Akari,” B.Sc. thesis, Computing Science, Radboud University, Nijmegen, Jan. 2021. [Online]. Available: https://www.cs.ru.nl/bachelors-theses/2021/Bram_Pulles___1015194___Analysis_of_Akari.pdf"),
  N("L. Sun, J. Browning and R. Perera, “Shedding some light on Light Up with Artificial Intelligence,” arXiv preprint arXiv:2107.10429, 2021."),
  N("A. Uejima, S. Masuda and T. Yamamoto, “Light Up Variants are NP-Complete,” IEICE Transactions on Information and Systems, vol. E109.D, no. 3, pp. 365–373, 2026, doi: 10.1587/transinf.2025FCP0003."),
  N("S. Katoch, S. S. Chauhan and V. Kumar, “A review on genetic algorithm: past, present, and future,” Multimedia Tools and Applications, vol. 80, pp. 8091–8126, 2021, doi: 10.1007/s11042-020-10139-6."),
  N("C. Cotta, “Harnessing memetic algorithms: a practical guide,” TOP, vol. 33, no. 2, pp. 327–356, 2025, doi: 10.1007/s11750-024-00694-8."),
);

// ------------------------------------------------------------------ assemble
function build(finalBody) {
  const doc = new Document({
    creator: "Akari project team",
    title: "Akari (Light Up) Puzzle Solver — Project Report",
    features: { updateFields: true },
    styles: {
      default: { document: { run: { font: FONT, size: 22 } } },
      paragraphStyles: [
        { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
          run: { font: FONT, size: 32, bold: true, color: "1F3864" },
          paragraph: { spacing: { before: 240, after: 140 }, keepNext: true, outlineLevel: 0 } },
        { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
          run: { font: FONT, size: 26, bold: true, color: "2E5395" },
          paragraph: { spacing: { before: 200, after: 100 }, keepNext: true, outlineLevel: 1 } },
        { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
          run: { font: FONT, size: 23, bold: true, color: "404040" },
          paragraph: { spacing: { before: 140, after: 80 }, keepNext: true, outlineLevel: 2 } },
      ],
    },
    numbering: { config: [
      { reference: "bullets", levels: [0, 1].map((level) => ({ level, format: LevelFormat.BULLET,
        text: level ? "–" : "•", alignment: AlignmentType.LEFT,
        style: { paragraph: { indent: { left: 360 + 360 * level, hanging: 260 } } } })) },
      { reference: "numbers", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.",
        alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 360, hanging: 260 } } } }] },
    ] },
    sections: [{
      properties: { page: { size: { width: 11906, height: 16838 },
        margin: { top: 1440, bottom: 1440, left: 1440, right: 1440 } } },
      footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.CENTER,
        children: [new TextRun({ children: ["Akari Puzzle Solver — page ", PageNumber.CURRENT], size: 16, color: GREY })] })] }) },
      children: finalBody,
    }],
  });
  return Packer.toBuffer(doc).then((buf) => { fs.writeFileSync(OUT, buf); console.log("wrote", OUT); });
}
build(body);
