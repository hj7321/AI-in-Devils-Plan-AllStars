import assert from "node:assert/strict";
import {mkdtempSync, rmSync} from "node:fs";
import {createRequire} from "node:module";
import {tmpdir} from "node:os";
import {dirname, join} from "node:path";
import {fileURLToPath} from "node:url";
import {after, test} from "node:test";
import {build} from "esbuild";

const directory = mkdtempSync(join(tmpdir(), "final-match-ui-"));
after(() => rmSync(directory, {recursive: true, force: true}));
const require = createRequire(import.meta.url), api = {};
for (const language of ["ko", "en"]) {
  const bundle = join(directory, `${language}.cjs`);
  await build({stdin: {contents: `import React from 'react'; import {renderToStaticMarkup} from 'react-dom/server'; import {MatchReplay} from './match-replay.jsx'; import {Home} from './home.jsx'; export * from './final-match.jsx'; export {rulesSummary} from './rule-summaries.js'; export {gameTitle} from './locale.js'; export const render = replay => renderToStaticMarkup(<MatchReplay replay={replay} transport={null}/>); export const renderHome = () => {globalThis.window={location:{pathname:"/",search:"",hash:""}};return renderToStaticMarkup(<Home onChooseCase={()=>{}}/>);};`, loader: "jsx", resolveDir: dirname(fileURLToPath(import.meta.url))}, outfile: bundle, bundle: true, platform: "node", format: "cjs", logLevel: "silent", loader: {".css": "empty", ".woff2": "empty", ".md": "text"}, define: {STATIC_REPLAY_BUILD: "false", "process.env.NODE_ENV": '"production"', "globalThis.location": JSON.stringify({search: language === "en" ? "?lang=en" : ""})}});
  api[language] = require(bundle);
}
const players = ["P01", "P02"], noop = () => {};
const event = (msg_type, data, visible_to = "all", agent_name = "System") => ({events: [{msg_type, content: typeof data === "string" ? data : JSON.stringify(data), visible_to, agent_name}]});
const zero = {P01: 0, P02: 0}, one = {P01: 1, P02: 0}, tied = {P01: 1, P02: 1};
const setup = event("final_setup", {version: 1, players, games: ["card_janggi", "color_link", "equation_traffic_light"], wins_to_champion: 2, pieces_benefit: false});
const game = (number, scores = zero) => event("final_game", {game: number, kind: ["card_janggi", "color_link", "equation_traffic_light"][number - 1], players, scores});
const pieces = [{id: "P01-K", player: "P01", kind: "king", x: 3, y: 6}, {id: "P01-P1", player: "P01", kind: "pawn", x: 2, y: 6}, {id: "P02-K", player: "P02", kind: "king", x: 3, y: 1}];
const janggi = [setup, game(1), event("janggi_setup", {game: 1, width: 5, height: 6, players, cards: ["rat", "horse", "monkey", "elephant", "giraffe"], homes: {P01: [3, 6], P02: [3, 1]}}), event("janggi_round", {game: 1, round: 1, replay: 0, first: "P01", pieces, scores: zero}),
  event("janggi_order", {game: 1, round: 1, player: "P01", cards: ["PRIVATE-ORDER-ONE", "rat"]}, ["P01"], "P01"),
  event("janggi_order", {game: 1, round: 1, player: "P02", cards: ["PRIVATE-ORDER-TWO", "horse"]}, ["P02"], "P02"),
  event("decision_note", {phase: "janggi_move", note: "PRIVATE-STRATEGY-ONE"}, ["P01"], "P01"),
  event("janggi_card", {game: 1, round: 1, player: "P01", card: "rat", remaining: 5}),
  event("janggi_card", {game: 1, round: 1, player: "P02", card: "horse", remaining: 5}),
  event("janggi_move", {game: 1, round: 1, turn: 1, player: "P01", controller: "P02", piece: "P01-K", from: [3, 6], to: [3, 5], pieces: pieces.map((p) => p.id === "P01-K" ? {...p, y: 5} : p), card: "rat", captured: null, timeout: true}),
  event("janggi_round_result", {game: 1, round: 1, replay: 0, winner: "P01", reason: "king_capture", scores: one, pieces}),
  event("final_game_result", {game: 1, kind: "card_janggi", winner: "P01", scores: one, rounds: 2})];
const cells = [[1, 2], [2, 2], [3, 2], [4, 2], [5, 2], [6, 2], [7, 2], [2, 3], [3, 3], [5, 3]];
const fixed = [{color: "X", x: 1, y: 2}, {color: "X", x: 7, y: 2}];
const color = [game(2, one), event("link_setup", {game: 2, size: 7, colors: ["A", "B", "X", "Y"], min_path: 6, players, goal: 3, board_pack: "original-v1"}),
  event("link_round", {game: 2, round: 1, first: "P02", scores: zero, cells, fixed, pieces: fixed, name: "CUTOUT-BOARD", width: 7, height: 7}),
  event("link_turn", {game: 2, round: 1, turn: 1, player: "P02", required: 1, remaining: {A: 2, B: 2}}),
  event("link_placement", {game: 2, round: 1, turn: 1, player: "P02", placed: [{color: "A", x: 2, y: 3}], pieces: [...fixed, {color: "A", x: 2, y: 3}], remaining: {A: 1, B: 2}}),
  event("link_challenge", {game: 2, round: 1, turn: 2, challenger: "P01", defender: "P02"}),
  event("link_proof", {game: 2, round: 1, player: "P02", paths: {X: cells.slice(0, 7)}, valid: true, reason: "valid", pieces: [...fixed, {color: "A", x: 2, y: 3}]}),
  event("link_round_result", {game: 2, round: 1, winner: "P02", reason: "proof_valid", scores: {P01: 0, P02: 1}}),
  event("final_game_result", {game: 2, kind: "color_link", winner: "P02", scores: tied, rounds: 3})];
const secret = (player, equation, duel = 1) => event("signal_secret", {game: 3, duel, player, equation, timeout: false, board: {image: `data:image/png;base64,PRIVATE-BOARD-${player}`}}, [player], player);
const signal = [game(3, tied), event("signal_setup", {game: 3, width: 9, players, symbols: ["0", "1", "+", "="]}),
  secret("P01", "11+22=033"), secret("P02", "22+33=055"),
  event("signal_ready", {game: 3, duel: 1, player: "P01"}), event("signal_ready", {game: 3, duel: 1, player: "P02"}),
  event("signal_turn", {game: 3, duel: 1, turn: 1}),
  event("signal_guess", {game: 3, duel: 1, turn: 1, player: "P01", guess: "33+44=077"}, ["P01"], "P01"),
  event("signal_guess", {game: 3, duel: 1, turn: 1, player: "P02", guess: "44+55=099"}, ["P02"], "P02"),
  event("signal_feedback", {game: 3, duel: 1, turn: 1, player: "P01", guess: "33+44=077", colors: ["green", "yellow", "red", "red", "red", "green", "red", "red", "yellow"]}, ["P01"], "P01"),
  event("signal_feedback", {game: 3, duel: 1, turn: 1, player: "P02", guess: "44+55=099", colors: [] , timeout: true}, ["P02"], "P02"),
  event("signal_round_result", {game: 3, duel: 1, turn: 2, winner: null, tied: true, secrets: {P01: "11+22=033", P02: "22+33=055"}, scores: zero}),
  secret("P01", "55+11=066", 2), event("signal_ready", {game: 3, duel: 2, player: "P01"}), secret("P02", "66+11=077", 2), event("signal_ready", {game: 3, duel: 2, player: "P02"}),
  event("signal_turn", {game: 3, duel: 2, turn: 1}),
  event("signal_round_result", {game: 3, duel: 2, turn: 1, winner: "P01", tied: false, secrets: {P01: "55+11=066", P02: "66+11=077"}, scores: one}),
  event("final_game_result", {game: 3, kind: "equation_traffic_light", winner: "P01", scores: {P01: 2, P02: 1}, rounds: 3}),
  event("final_finish", {winner: "P01", runner_up: "P02", scores: {P01: 2, P02: 1}, games: []}),
  event("match_result", {ranking: players, ranking_groups: [["P01"], ["P02"]], winner: "P01", scores: {P01: 2, P02: 1}, pieces: zero, eliminated: [], survivors: players, games: []})];
const steps = [...janggi, ...color, ...signal];
function render(steps, {language = "ko", view = "public", frame = steps.length, selected = "P02", title = "7일차 결승전 · FINAL MATCH", finalScores} = {}) {
  return api[language].render({id: "final-demo", match: {format: "match", game: title, players, steps, final_scores: finalScores}, frame, view, selected, choosePlayer: noop, chooseView: noop, seek: noop, mode: "paused"});
}
const indexOf = (type, nth = 0) => steps.map((step, index) => [step.events[0].msg_type, index + 1]).filter(([t]) => t === type)[nth]?.[1];

test("ko/en: all five public animal cards draw exact movement patterns and keep hidden orders undisclosed", () => {
  // Independent expected destinations: do not import the engine's geometry.
  const destinations = {
    rat: [[-1, 0], [0, -1], [0, 1], [1, 0]],
    horse: [[-2, -1], [-2, 1], [-1, -2], [-1, 2], [1, -2], [1, 2], [2, -1], [2, 1]],
    monkey: [[-1, -1], [-1, 0], [-1, 1], [0, -1], [0, 1], [1, -1], [1, 0], [1, 1]],
    elephant: [[-2, -2], [-2, 2], [-1, -1], [-1, 1], [1, -1], [1, 1], [2, -2], [2, 2]],
    giraffe: [[-2, 0], [0, -2], [0, 2], [2, 0]],
  };
  const descendants = (node) => Array.isArray(node) ? node.flatMap(descendants)
    : node && typeof node === "object" ? [node, ...descendants(node.props?.children)] : [];
  const sorted = (points) => points.map((point) => point.join(",")).sort();
  const beforeReveal = janggi.slice(0, janggi.findIndex((step) => step.events[0].msg_type === "janggi_card"));
  for (const language of ["ko", "en"]) {
    for (const view of ["public", "P01", "P02", "operator"]) {
      assert.doesNotMatch(render(beforeReveal, {language, view}), /data-movement-card=/,
        `${language}/${view}: a private order must not reveal a movement diagram`);
    }
    for (const [card, expected] of Object.entries(destinations)) {
      const diagram = api[language].JanggiMovementDiagram({card, color: "#9dd6ff"});
      assert.equal(diagram.type, "g");
      assert.equal(diagram.props["data-movement-card"], card);
      const mode = ["horse", "giraffe"].includes(card) ? "jump" : "walk";
      assert.equal(diagram.props["data-move-mode"], mode);
      const nodes = descendants(diagram);
      const targets = nodes.filter((node) => node.props?.["data-move-dx"] !== undefined || node.props?.["data-move-dy"] !== undefined);
      const actual = targets.map(({props}) => {
        const dx = props["data-move-dx"], dy = props["data-move-dy"];
        assert.ok(Number.isInteger(dx) && Number.isInteger(dy), `${card}: integer destination offsets`);
        assert.ok((dx !== 0 || dy !== 0) && Math.abs(dx) <= 2 && Math.abs(dy) <= 2);
        return [dx, dy];
      });
      assert.deepEqual(sorted(actual), sorted(expected), `${language}/${card}: exact destinations without duplicates`);
      const origins = nodes.filter((node) => [true, "true"].includes(node.props?.["data-move-origin"]));
      assert.equal(origins.length, 1, `${card}: one current-position marker`);
      assert.equal(origins[0].type, "circle");
      const targetNodes = new Set(targets.flatMap(descendants));
      const grid = nodes.filter((node) => node.type === "rect" && !targetNodes.has(node));
      assert.equal(grid.length, 25, `${card}: five by five grid`);
      const centers = (axis, size) => [...new Set(grid.map(({props}) => Number(props[axis]) + Number(props[size]) / 2))].sort((a, b) => a - b);
      const xs = centers("x", "width"), ys = centers("y", "height");
      assert.equal(xs.length, 5);
      assert.equal(ys.length, 5);
      assert.equal(Number(origins[0].props.cx ?? 0), xs[2], `${card}: marker centered horizontally`);
      assert.equal(Number(origins[0].props.cy ?? 0), ys[2], `${card}: marker centered vertically`);
      for (const target of targets) {
        const marker = descendants(target).find((node) => node.type === "rect");
        assert.ok(marker, `${card}: visible destination marker`);
        assert.equal(Number(marker.props.x) + Number(marker.props.width) / 2,
          xs[2] + target.props["data-move-dx"] * (xs[3] - xs[2]));
        assert.equal(Number(marker.props.y) + Number(marker.props.height) / 2,
          ys[2] + target.props["data-move-dy"] * (ys[3] - ys[2]));
      }
      const dashed = nodes.some((node) => node.props?.strokeDasharray != null && node.props.strokeDasharray !== "none");
      assert.equal(dashed, mode === "jump", `${card}: only jumping paths are dashed`);
      const revealed = [...beforeReveal, event("janggi_card", {game: 1, round: 1, player: "P01", card, remaining: 5})];
      const html = render(revealed, {language, view: "public"});
      assert.match(html, new RegExp(`data-current-card="${card}"`));
      assert.match(html, new RegExp(`data-movement-card="${card}"`));
      assert.equal((html.match(/data-movement-card=/g) ?? []).length, 1, "only the publicly revealed card has a diagram");
    }
    assert.equal(api[language].JanggiMovementDiagram({card: "unknown", color: "#9dd6ff"}), null);
  }
});

for (const language of ["ko", "en"]) {
  test(`${language}: every prefix and perspective renders only state already recorded, from frame zero through champion`, () => {
    for (const view of ["public", "P01", "P02", "operator"]) for (let frame = 0; frame <= steps.length; frame++) {
      const html = render(steps, {language, view, frame});
      assert.equal(html, render(steps.slice(0, frame), {language, view, frame}), `${view}, frame ${frame} reads no later event`);
      assert.match(html, /final-records/);
      assert.match(html, /final-information/);
      assert.doesNotMatch(html, /match-talk|Conversations and Actions|대화와 행동|PRIVATE-BOARD-/);
      if (frame < indexOf("final_game", 1)) assert.match(html, /data-final-board="card_janggi"/);
      else if (frame < indexOf("final_game", 2)) assert.match(html, /data-final-board="color_link"/);
      else assert.match(html, /data-final-board="equation_traffic_light"/);
      if (view === "public") assert.doesNotMatch(html, /PRIVATE-ORDER-|PRIVATE-STRATEGY-|33\+44=077|44\+55=099/);
      if (view === "P01") assert.doesNotMatch(html, /PRIVATE-ORDER-TWO|44\+55=099/);
      if (view === "P02") assert.doesNotMatch(html, /PRIVATE-ORDER-ONE|PRIVATE-STRATEGY-ONE|33\+44=077/);
      if (frame < indexOf("final_finish")) assert.doesNotMatch(html, /class="final-champion"/);
    }
    const first = render(steps, {language, frame: 0});
    assert.doesNotMatch(first, /data-janggi-piece=|data-link-piece=|data-signal-value=/);
    assert.match(first, language === "ko" ? /7일차 결승전/ : /Day 7 Final/);
    assert.match(first, /match-strategy/);
  });
  test(`${language}: card board reflects public cards, a timeout controller and pieces while orders stay owner-only`, () => {
    const html = render(janggi, {language, view: "public", selected: ""});
    assert.match(html, /data-board-size="5x6"/);
    assert.match(html, /data-current-card="rat"/);
    assert.match(html, /data-current-card="horse"/);
    assert.match(html, /data-janggi-piece="P01-K"/);
    assert.match(html, language === "ko" ? /P02 대리 이동/ : /moved by P02/);
    assert.match(render(janggi, {language, view: "P01"}), /PRIVATE-ORDER-ONE/);
    assert.match(render(janggi, {language, view: "operator"}), /PRIVATE-ORDER-TWO/);
  });
  test(`${language}: Color Link honors its nonrectangular cell mask, labeled endpoints and paths beneath pieces`, () => {
    const html = render([...janggi, ...color], {language});
    assert.equal((html.match(/data-link-cell=/g) ?? []).length, cells.length);
    assert.doesNotMatch(html, /data-link-cell="1,1"|data-link-cell="4,3"/);
    assert.equal((html.match(/data-fixed="true"/g) ?? []).length, 2);
    assert.match(html, /data-link-piece="A"/);
    assert.match(html, /data-link-path="X"/);
    assert.ok(html.indexOf('data-link-path="X"') < html.indexOf('data-link-piece="X"'));
    const failed = event("link_proof", {game: 2, round: 1, player: "P02", valid: false, paths: {A: "malformed", B: null}, reason: "invalid_path"});
    assert.doesNotMatch(render([...janggi, ...color, failed], {language}), /data-link-path=/);
  });
  test(`${language}: equation view guards both secret and feedback even with another player selected and reveals secrets only at duel end`, () => {
    const frame = indexOf("signal_feedback", 1);
    const publicHtml = render(steps, {language, frame, view: "public"});
    assert.doesNotMatch(publicHtml, /data-signal-value=|11\+22=033|22\+33=055/);
    const own = render(steps, {language, frame, view: "P01", selected: "P02"});
    assert.match(own, /data-signal-value="11\+22=033"/);
    assert.match(own, /data-signal-value="33\+44=077"/);
    assert.doesNotMatch(own, /22\+33=055|44\+55=099/);
    const revealed = render(steps, {language, frame: indexOf("signal_round_result"), view: "public"});
    assert.match(revealed, /data-signal-value="11\+22=033"/);
    assert.match(revealed, /data-signal-value="22\+33=055"/);
    assert.doesNotMatch(revealed, /33\+44=077|44\+55=099/);
    const newDuel = render(steps, {language, frame: indexOf("signal_ready", 2), view: "public"});
    assert.doesNotMatch(newDuel, /data-signal-value=/);
    const final = render(steps, {language});
    assert.match(final, /class="final-champion" data-champion="P01"/);
    assert.match(final, language === "ko" ? /준우승/ : /Runner-up/);
  });
  test(`${language}: a two-game sweep names champion and explicitly skips the third game`, () => {
    const sweep = [...janggi, ...color.slice(0, -1), event("final_game_result", {game: 2, kind: "color_link", winner: "P01", scores: {P01: 2, P02: 0}, rounds: 3}), event("final_finish", {winner: "P01", runner_up: "P02", scores: {P01: 2, P02: 0}, games: []})];
    const html = render(sweep, {language});
    assert.match(html, language === "ko" ? /3경기는 진행하지 않습니다/ : /Game 3 is not played/);
    assert.match(html, /data-final-board="color_link"/);
    assert.doesNotMatch(html, /data-final-board="equation_traffic_light"/);
  });
}

test("history buttons seek exact recorded events, and owner helpers reject a cross-player selection", () => {
  const seen = [];
  const rows = [{type: "final_game", game: 1, kind: "card_janggi", step: 2}, {type: "final_game_result", game: 1, kind: "card_janggi", winner: "P01", scores: one, step: 12}];
  const list = api.en.FinalHistoryList({rows, replay: {match: {players}, seek: (step) => seen.push(step)}});
  list.props.children[0].props.children.props.onClick();
  list.props.children[1].props.children.props.onClick();
  assert.deepEqual(seen, [12, 2]);
  const state = {finalPerspective: "P01", signalSecrets: {P02: {equation: "HIDDEN"}}, signalFeedback: {P02: {guess: "HIDDEN"}}};
  assert.deepEqual(api.en.finalSignalView(state, "P02"), {secret: null, feedback: null, guess: null});
});
test("reducers copy payloads, clear stale boards/private state between games and clear secrets on a new duel", () => {
  const state = {};
  for (const [i, step] of steps.entries()) api.en.applyFinalEvent(state, step.events[0].msg_type, JSON.parse(step.events[0].content), {step: i + 1});
  assert.deepEqual(state.finalScores, {P01: 2, P02: 1});
  assert.deepEqual(state.janggiOrders, {});
  assert.deepEqual(state.linkPieces, []);
  assert.equal(state.signalDuel, 2);
  const data = {game: 1, round: 1, first: "P01", pieces, scores: zero};
  const original = structuredClone(data);
  api.en.applyFinalEvent(state, "janggi_round", data);
  state.janggiPieces[0].x = 99;
  assert.deepEqual(data, original);
});
test("final title and English rules retain best-of-three, private feedback and path length", () => {
  assert.equal(api.en.gameTitle("7일차 결승전 · FINAL MATCH"), "Day 7 Final · FINAL MATCH");
  assert.match(api.en.rulesSummary("FINAL MATCH · 결승전", ""), /first to win two games/);
  assert.match(api.en.rulesSummary("컬러 링크", ""), /at least six cells/);
  assert.match(api.en.rulesSummary("수식 신호등", ""), /feedback remain private/);
});

for (const language of ["ko", "en"]) test(`${language}: section jumps include observed public games and rounds, excluding future and private events`, () => {
  const events = [...steps.map((step) => step.events[0]), event("rules", "plain Korean rules").events[0]];
  assert.deepEqual(api[language].finalChapterOptions(events, 0), []);
  const early = api[language].finalChapterOptions(events, janggi.length);
  assert.ok(early.some((option) => option.value === String(indexOf("final_game"))));
  assert.ok(early.some((option) => option.value === String(indexOf("janggi_round"))));
  assert.ok(early.every((option) => Number(option.value) <= janggi.length));
  assert.ok(early.every((option) => !/PRIVATE|color|Color|컬러|signal|Traffic|신호/.test(option.label)));
  const full = api[language].finalChapterOptions(events, events.length);
  assert.ok(full.some((option) => option.value === String(indexOf("final_game", 2))));
  assert.ok(full.some((option) => option.value === String(indexOf("signal_turn"))));
  assert.ok(full.some((option) => option.value === String(indexOf("final_finish"))));
  assert.ok(full.every((option) => events[Number(option.value) - 1].visible_to === "all"));
});

const viewerBoards = [{"round":1,"width":9,"height":9,"mask":[".........",".........",".........",".........",".........",".........",".........",".........","........."],"fixed":{"X":[[2,2],[3,7]],"Y":[[7,2],[2,4]]},"usable_cells":81},{"round":2,"width":11,"height":11,"mask":["...........",".#########.",".#.......#.",".#.##.##.#.",".#.#...#.#.",".#.#.#.#.#.",".#.#...#.#.",".#.#####.#.",".#.......#.",".####.####.","..........."],"fixed":{},"usable_cells":74},{"round":3,"width":11,"height":11,"mask":["####.......","#####......","######.....","#####......","####.......","###.....#..","##.....###.","#.....#####",".....######","....#######","...########"],"fixed":{"X":[[11,1],[1,11]]},"usable_cells":61},{"round":4,"width":10,"height":11,"mask":["..........","..........","..........","..........","..........","..........","..........","..........","..........","..........",".........."],"fixed":{},"usable_cells":110},{"round":5,"width":9,"height":11,"mask":[".........",".........",".........",".........",".........",".###.###.",".........",".........",".........",".........","........."],"fixed":{"X":[[3,2],[8,10]],"Y":[[7,3],[2,9]]},"usable_cells":93}];
for (const language of ["ko", "en"]) test(`${language}: all five viewer-reconstruction masks fit their real dimensions, holes and fixed endpoints`, () => {
  for (const board of viewerBoards) {
    const cells = board.mask.flatMap((line, y) => [...line].flatMap((cell, x) => cell === "." ? [[x + 1, y + 1]] : []));
    const fixed = Object.entries(board.fixed).flatMap(([color, cells]) => cells.map(([x, y]) => ({color, x, y})));
    const round = {game: 2, round: board.round, first: "P01", scores: zero, width: board.width, height: board.height, cells, fixed, pieces: fixed, name: `viewer_round_${board.round}`};
    const rows = [setup, game(2), event("link_setup", {game: 2, players, goal: 3, board_pack: "viewer-log-v1"}), event("link_round", round)];
    const html = render(rows, {language});
    assert.match(html, new RegExp(`data-board-width="${board.width}" data-board-height="${board.height}"`));
    assert.equal((html.match(/data-link-cell=/g) ?? []).length, board.usable_cells);
    assert.equal((html.match(/data-link-column=/g) ?? []).length, board.width);
    assert.equal((html.match(/data-link-row=/g) ?? []).length, board.height);
    assert.equal((html.match(/data-fixed="true"/g) ?? []).length, fixed.length);
    for (const piece of fixed) assert.match(html, new RegExp(`data-link-piece="${piece.color}" data-link-position="${piece.x},${piece.y}" data-fixed="true"`));
    board.mask.forEach((line, y) => [...line].forEach((cell, x) => {
      if (cell === "#") assert.ok(!html.includes(`data-link-cell="${x + 1},${y + 1}"`));
    }));
    const layout = api[language].linkBoardLayout(round);
    assert.ok(layout.size >= 32, "eleven-cell boards keep legible glyphs");
    assert.ok(layout.left >= 40 && layout.top >= 48);
    assert.ok(layout.left + layout.width * layout.size < 600);
    assert.ok(layout.top + layout.height * layout.size < 410);
    for (const cell of cells) {const [x, y] = layout.point(cell); assert.ok(x > 20 && x < 620 && y > 40 && y < 420);}
    assert.match(html, language === "ko" ? new RegExp(`게임판 ${board.round}`) : new RegExp(`Board ${board.round}`));
  }
});

const separateTitles = ["7일차 결승 1경기 · 카드 장기", "7일차 결승 2경기 · 컬러 링크", "7일차 결승 3경기 · 수식 신호등"];
for (const language of ["ko", "en"]) test(`${language}: three separate final entries start on their own board, carry only predecessor wins and crown only on final_finish`, () => {
  const portions = [janggi, [event("final_setup", {version: 1, players, games: ["card_janggi", "color_link", "equation_traffic_light"], scores: one}), ...color], [event("final_setup", {version: 1, players, games: ["card_janggi", "color_link", "equation_traffic_light"], scores: tied}), ...signal]];
  for (let index = 0; index < portions.length; index++) {
    const rows = portions[index], title = separateTitles[index], finalScores = [zero, one, tied][index];
    const initial = render(rows, {language, title, finalScores, frame: 0});
    assert.match(initial, new RegExp(`data-final-board="${["card_janggi", "color_link", "equation_traffic_light"][index]}"`));
    assert.doesNotMatch(initial, /data-janggi-piece=|data-link-piece=|data-signal-value=|class="final-champion"/);
    if (index === 1) assert.doesNotMatch(initial, /data-board-width=|data-board-height=|data-link-column=|data-link-row=/);
    assert.match(initial, new RegExp(`P01<\/th><td>${finalScores.P01}<\/td>`));
    const afterSetup = render(rows, {language, title, finalScores, frame: 1});
    assert.match(afterSetup, new RegExp(`P01<\/th><td>${finalScores.P01}<\/td>`));
    for (const view of ["public", "P01", "P02", "operator"]) for (let frame = 0; frame <= rows.length; frame++) {
      const html = render(rows, {language, title, finalScores, frame, view});
      assert.equal(html, render(rows.slice(0, frame), {language, title, finalScores, frame, view}), `${title}, ${view}, ${frame}`);
    }
    if (index < 2) {
      const completed = [...rows, event("match_result", {ranking: players, winner: players[index], scores: index ? tied : one, survivors: players, eliminated: [], pieces: zero})];
      assert.doesNotMatch(render(completed, {language, title, finalScores}), /class="final-champion"|data-champion=/);
    }
  }
  const sweep = [event("final_setup", {players, scores: one}), game(2, one), event("final_game_result", {game: 2, kind: "color_link", winner: "P01", scores: {P01: 2, P02: 0}, rounds: 3}), event("final_finish", {winner: "P01", runner_up: "P02", scores: {P01: 2, P02: 0}, games: []})];
  const champion = render(sweep, {language, title: separateTitles[1], finalScores: one});
  assert.match(champion, /class="final-champion" data-champion="P01"/);
  assert.match(champion, language === "ko" ? /3경기는 진행하지 않습니다/ : /Game 3 is not played/);
  const home = api[language].renderHome();
  for (const title of separateTitles) for (const part of api[language].gameTitle(title).split(" · ")) assert.ok(home.includes(part), part);
  assert.ok(!home.includes('>FINAL MATCH<'));
});
