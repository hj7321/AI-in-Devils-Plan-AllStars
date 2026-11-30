import assert from "node:assert/strict";
import {mkdtempSync, rmSync} from "node:fs";
import {createRequire} from "node:module";
import {tmpdir} from "node:os";
import {dirname, join} from "node:path";
import {fileURLToPath} from "node:url";
import {after, test} from "node:test";
import {build} from "esbuild";
import {createElement} from "react";

const directory = mkdtempSync(join(tmpdir(), "late-exile-ui-"));
after(() => rmSync(directory, {recursive: true, force: true}));
const require = createRequire(import.meta.url), api = {};
for (const language of ["ko", "en"]) {
  const bundle = join(directory, `${language}.cjs`);
  await build({stdin: {contents: `import React from 'react'; import {renderToStaticMarkup} from 'react-dom/server'; import {MatchReplay} from './match-replay.jsx'; export * from './late-exile.jsx'; export {rulesSummary} from './rule-summaries.js'; export {gameTitle} from './locale.js'; export {Table} from './records.jsx'; export const render = replay => renderToStaticMarkup(<MatchReplay replay={replay} transport={null}/>);`, loader: "jsx", resolveDir: dirname(fileURLToPath(import.meta.url))}, outfile: bundle, bundle: true, platform: "node", format: "cjs", logLevel: "silent", loader: {".css": "empty", ".woff2": "empty", ".md": "text"}, define: {STATIC_REPLAY_BUILD: "false", "process.env.NODE_ENV": '"production"', "globalThis.location": JSON.stringify({search: language === "en" ? "?lang=en" : ""})}});
  api[language] = require(bundle);
}
const noop = () => {}, four = ["P01", "P02", "P03", "P04"], two = four.slice(0, 2);
const plainText = (html) => html.replace(/<[^>]+>/g, " ");
const event = (msg_type, data, visible_to = "all", agent_name = "System") => ({events: [{msg_type, content: typeof data === "string" ? data : JSON.stringify(data), visible_to, agent_name}]});
const picture = (id) => ({id, image: `data:image/png;base64,${id}`, width: 1000, height: 760, grid: {columns: 5, rows: 5, left: 25, top: 70, cell_width: 190, cell_height: 132}});
const flagSetup = event("flag_setup", {version: 2, players: four, normal_rounds: 3, survivor_count: 3, study_seconds: 30, blank_seconds: 5, answer_seconds: 60});
const flagPhase = (stage, id, round = 1) => event("flag_phase", {round, players: four, overtime: false, stage, picture: id ? picture(id) : null});
const flagResults = event("flag_result", {round: 1, players: four, overtime: false, scores: Object.fromEntries(four.map((p) => [p, 3])), totals: Object.fromEntries(four.map((p) => [p, 3])), correct: [2, 4, 6, 8, 10], picture: picture("CHOICES"), answers: Object.fromEntries(four.map((p) => [p, {marks: [1, 2, 4, 6, 9], correct: [2, 4, 6], score: 3}]))});
const flagSteps = [flagSetup, flagPhase("observe", "STUDY-SECRET"), event("flag_frame", {round: 1, index: 5, seconds: 1, picture: picture("SINGLE-STUDY")}), event("flag_memory", {round: 1, player: "P01", memory: "PRIVATE-MEMORY-ONE"}, ["P01"], "P01"), event("flag_memory", {round: 1, player: "P02", memory: "PRIVATE-MEMORY-TWO"}, ["P02"], "P02"), flagPhase("blank"), flagPhase("answer", "CHOICES"), event("flag_marks", {round: 1, player: "P01", marks: [1, 2, 4, 6, 9]}, ["P01"], "P01")];
function render(steps, game, players, {language = "ko", view = "public", selected = "", frame = steps.length} = {}) {
  return api[language].render({id: "late-exile-demo", match: {game, players, steps}, frame, view, selected, choosePlayer: noop, chooseView: noop, seek: noop, mode: "paused"});
}
const flagRender = (steps, options) => render(steps, "유배지 매치 6 · 만국기", four, options);
const rectSetup = event("rect_setup", {version: 2, players: four, survivor_count: 2, priority: four, limit_seconds: 300, answer_seconds: 10});
const rectQuestion = (question = 1) => event("rect_question", {round: 1, question, players: four, board: picture(`RECT-${question}`), target: 7, limit_seconds: 300});
const rectRender = (steps, options) => render(steps, "유배지 매치 7 · 네모 세기", four, options);
const gomokuSetup = event("gomoku_setup", {version: 1, players: two, size: 15, colors: {P01: "black", P02: "white"}, points_per_round: 10});
const gameStart = (game = 1, first_selector = "P01") => event("gomoku_game", {game, replay: game - 1, first_selector});
const gomokuRound = event("gomoku_round", {game: 1, round: 1, selector: "P01"});
const points = [[1, 1], [2, 1], [3, 1]];
const gomokuSteps = [gomokuSetup, gameStart(), gomokuRound,
  event("gomoku_wallet", {game: 1, round: 1, player: "P01", available: 991, carry: 771}, ["P01"], "P01"),
  event("gomoku_wallet", {game: 1, round: 1, player: "P02", available: 992, carry: 772}, ["P02"], "P02"),
  event("gomoku_select", {game: 1, round: 1, selector: "P01", points}),
  event("gomoku_bid", {game: 1, round: 1, player: "P01", bids: [111, 222, 333], spent: 666, remaining: 325, carry: 162}, ["P01"], "P01"),
  event("gomoku_bid", {game: 1, round: 1, player: "P02", bids: [112, 223, 334], spent: 669, remaining: 323, carry: 161}, ["P02"], "P02")];
const placement = event("gomoku_placement", {game: 1, round: 1, selector: "P01", points, owners: ["P01", "P02", "P01"], stones: [{x: 1, y: 1, player: "P01"}, {x: 2, y: 1, player: "P02"}, {x: 3, y: 1, player: "P01"}], winning_lines: {P01: [], P02: []}});
const gomokuRender = (steps, options) => render(steps, "유배지 매치 8 · 포인트 오목", two, options);
const flagScoreEvent = (round, scores, totals, overtime = false) => {
  const players = Object.keys(scores), correct = [2, 4, 6, 8, 10];
  return event("flag_result", {round, players, overtime, scores, totals, correct, picture: picture(`SCORES-${round}`),
    answers: Object.fromEntries(players.map((player) => [player, {score: scores[player], correct: correct.slice(0, scores[player]), marks: [...correct.slice(0, scores[player]), ...[1, 3, 5, 7, 9].slice(0, 5 - scores[player])]}]))});
};
const equalScores = (score) => Object.fromEntries(four.map((player) => [player, score]));
const tiedMain = [flagSetup, flagScoreEvent(1, equalScores(5), equalScores(5)), flagScoreEvent(2, equalScores(4), equalScores(9)), flagScoreEvent(3, equalScores(5), equalScores(14))];
function flagScoreTable(html, language, final = true) {
  const caption = language === "ko" ? final ? "최종 순위" : "참가자 점수" : final ? "Final standings" : "Player scores";
  const table = html.match(new RegExp(`<table[^>]*><caption>${caption}</caption>([\\s\\S]*?)</table>`))?.[1];
  assert.ok(table, `Missing ${caption} table`);
  const cells = (row) => [...row.matchAll(/<t[hd][^>]*>([\s\S]*?)<\/t[hd]>/g)].map((match) => plainText(match[1]).replace(/\s+/g, " ").trim());
  const body = table.match(/<tbody>([\s\S]*?)<\/tbody>/)?.[1] ?? "";
  return {headers: cells(table.match(/<thead><tr>([\s\S]*?)<\/tr><\/thead>/)?.[1] ?? ""), rows: [...body.matchAll(/<tr[^>]*>([\s\S]*?)<\/tr>/g)].map((match) => cells(match[1]))};
}

test("tables keep distinct row identities for pending ranks, ties and element labels", () => {
  for (const language of ["ko", "en"]) {
    for (const ranks of [["–", "–", "–", "–"], [1, 1, 1, 4], [1, 2, 3, 4],
                         four.map((player) => createElement("span", null, player))]) {
      const rows = four.map((player, index) => [ranks[index], player, index]);
      const table = api[language].Table({caption: "Scores", headers: ["Rank", "Player", "Score"], rows});
      const body = table.props.children.props.children.find((child) => child.type === "tbody");
      assert.equal(body.props.children.length, four.length);
      assert.equal(new Set(body.props.children.map((row) => row.key)).size, four.length);
    }
  }
});

for (const language of ["ko", "en"]) {
  test(`${language}: all arena footers prioritize completed results over the last active phase`, () => {
    const footer = (html) => plainText(html.match(/<text[^>]*class="exile-room-caption"[^>]*>([\s\S]*?)<\/text>/)?.[1] ?? "").trim();
    const flags = [...flagSteps, flagResults];
    const flagsEnd = event("match_result", {ranking: four, survivors: four.slice(0, 3), eliminated: ["P04"], scores: equalScores(3)});
    const rectangles = [rectSetup, rectQuestion()];
    const rectanglesEnd = event("match_result", {ranking: four, survivors: two, eliminated: four.slice(2)});
    const completed = language === "ko" ? "최종 결과 · 경기 종료" : "Final results · Match complete";
    for (const [renderGame, steps, ending] of [[flagRender, flags, flagsEnd], [rectRender, rectangles, rectanglesEnd]]) {
      assert.notEqual(footer(renderGame(steps, {language})), completed);
      assert.equal(footer(renderGame([...steps, ending], {language})), completed);
    }
    const gomoku = [...gomokuSteps, placement, event("gomoku_round", {game: 1, round: 8, selector: "P02"})];
    const finish = event("gomoku_finish", {winner: "P02", eliminated: ["P01"], pieces_awarded: {P01: 0, P02: 5}});
    const result = event("match_result", {ranking: ["P02", "P01"], survivors: ["P02"], eliminated: ["P01"], pieces: {P01: 0, P02: 5}});
    assert.equal(footer(gomokuRender(gomoku, {language})), language === "ko" ? "8라운드 · P02 교점 선택" : "Round 8 · P02 selects intersections");
    for (const ending of [[finish], [result], [finish, result]]) {
      assert.equal(footer(gomokuRender([...gomoku, ...ending], {language})), language === "ko" ? "P02 · 본선 복귀" : "P02 · Returns to main match");
    }
  });
  test(`${language}: late-exile information panels remain keyboard accessible with long histories and explain empty states`, () => {
    const manyFlags = [flagSetup, ...Array.from({length: 40}, (_, index) => flagScoreEvent(index + 1, equalScores(3), equalScores(3 * (index + 1)), index > 2))];
    const manyRectangles = [rectSetup, ...Array.from({length: 40}, (_, index) => [rectQuestion(index + 1),
      event("rect_attempt", {round: 1, question: index + 1, player: "P01", count: index, correct: false})]).flat()];
    const manyPlacements = [gomokuSetup, gameStart(), ...Array.from({length: 40}, (_, index) => {
      const data = JSON.parse(placement.events[0].content);
      return event("gomoku_placement", {...data, round: index + 1});
    })];
    for (const [renderGame, history, panel, labelledBy] of [[flagRender, manyFlags, "flag-information-panel", "flag-rounds"],
      [rectRender, manyRectangles, "rect-information-panel", "rect-attempts"],
      [gomokuRender, manyPlacements, "gomoku-information-panel", "gomoku-placements"]]) {
      for (const steps of [[], history]) {
        const html = renderGame(steps, {language});
        const tag = html.match(new RegExp(`<div[^>]*id="${panel}"[^>]*>`))?.[0];
        assert.ok(tag, panel);
        assert.match(tag, /role="tabpanel"/);
        assert.match(tag, /tabindex="0"/, "scrolling histories must be reachable by keyboard");
        assert.match(tag, new RegExp(`aria-labelledby="${labelledBy}"`));
        assert.ok(html.includes(`id="${labelledBy}"`), "panel is named by its active tab");
      }
      const html = renderGame(history, {language});
      assert.match(html, language === "ko" ? /40라운드|문제 40/ : /Round 40|Question 40/);
    }
    assert.match(rectRender([], {language}), language === "ko" ? /아직 기록된 항목이 없어요/ : /No records are available yet/);
    assert.match(gomokuRender([], {language}), language === "ko" ? /돌 배치가 공개되면 라운드 기록/ : /Round history appears when stone placements are revealed/);
  });
  test(`${language}: all late-exile perspectives render exactly the observed prefix, including chapter choices`, () => {
    const flags = [...flagSteps, flagResults, event("match_result", {ranking: four, scores: equalScores(3), survivors: four.slice(0, 3), eliminated: ["P04"]})];
    const rectangles = [rectSetup, rectQuestion(), event("rect_buzz", {round: 1, question: 1, player: "P01"}),
      event("rect_attempt", {round: 1, question: 1, player: "P01", count: 17, correct: false}),
      event("rect_question_end", {round: 1, question: 1, count: 21, winner: null}), rectQuestion(2),
      event("rect_round_result", {round: 1, question: 2, count: 13, winner: "P02", rank: 1})];
    const gomoku = [...gomokuSteps, placement, event("gomoku_game_result", {game: 1, round: 1, winner: "P02", reason: "five", counts: {P01: 0, P02: 1}}),
      event("gomoku_finish", {winner: "P02", eliminated: ["P01"], pieces_awarded: {P01: 0, P02: 5}})];
    for (const [renderGame, history] of [[flagRender, flags], [rectRender, rectangles], [gomokuRender, gomoku]]) {
      for (const view of ["public", "P01", "P02", "operator"]) for (let frame = 0; frame <= history.length; frame++) {
        assert.equal(renderGame(history, {language, view, selected: "P02", frame}),
          renderGame(history.slice(0, frame), {language, view, selected: "P02", frame}),
          `${view} at ${frame} must not expose future answers, returnees or section labels`);
      }
    }
  });
  test(`${language}: Flags uses four distinct platforms, retains strategy tabs and hides study images while answering`, () => {
    const study = flagRender(flagSteps, {language, frame: 3});
    assert.match(study, /SINGLE-STUDY/);
    assert.equal((study.match(/class="exile-lift"/g) ?? []).length, 4);
    const positions = [...study.matchAll(/class="exile-player" style="([^"]+)"/g)].map((match) => match[1]);
    assert.equal(new Set(positions).size, 4);
    assert.deepEqual(positions.slice(0, 4), ["left:11.5%;top:29%", "left:88.5%;top:29%", "left:11.5%;top:76%", "left:88.5%;top:76%"]);
    const answer = flagRender(flagSteps, {language});
    assert.match(answer, /CHOICES/);
    assert.doesNotMatch(answer, /STUDY-SECRET|SINGLE-STUDY|PRIVATE-MEMORY/);
    assert.match(answer, /match-strategy/);
    assert.match(answer, /flag-rounds/);
    assert.doesNotMatch(answer, /match-talk/);
    assert.match(answer, language === "ko" ? /앞서 관찰한 국기 5개/ : /flags among 25 that appeared earlier/);
    assert.match(answer, language === "ko" ? /4명 중 상위 3명이 생존/ : /top 3 of 4 players survive/);
    const own = flagRender(flagSteps, {language, view: "P01", selected: "P02"});
    assert.match(own, /PRIVATE-MEMORY-ONE/);
    assert.doesNotMatch(own, /PRIVATE-MEMORY-TWO|data-answer=/);
    assert.match(own, /data-mark="1"/);
    assert.match(own, /class="flag-choice"/);
  });
  test(`${language}: Flags reveals correct circles and round scores, then lowers only eliminated players`, () => {
    const final = event("match_result", {ranking: four, scores: Object.fromEntries(four.map((p) => [p, 9])), survivors: four.slice(0, 3), eliminated: four.slice(3)});
    const html = flagRender([...flagSteps, flagResults, final], {language});
    assert.match(html, /data-answer="10"/);
    assert.match(html, /flag-answers/);
    assert.equal((html.match(/data-status="eliminated"/g) ?? []).length, 1);
    assert.equal((html.match(/data-status="safe"/g) ?? []).length, 3);
    assert.match(html, language === "ko" ? /정답 국기/ : /Correct flags/);
  });
  test(`${language}: Flags separates tied main totals from the deciding overtime round without adding its points`, () => {
    const scores = {P01: 5, P02: 5, P03: 5, P04: 4};
    const overtime = {round: 25, players: four, slots: 3, scores};
    const steps = [...tiedMain, event("flag_tiebreak", overtime), flagScoreEvent(25, scores, equalScores(14), true), event("match_result", {ranking: four, ranking_groups: [four.slice(0, 3), ["P04"]], scores: equalScores(14), survivors: four.slice(0, 3), eliminated: ["P04"], tiebreaks: [overtime]})];
    const html = flagRender(steps, {language});
    const {headers, rows} = flagScoreTable(html, language);
    assert.ok(html.indexOf(`<caption>${language === "ko" ? "최종 순위" : "Final standings"}</caption>`) < html.indexOf('class="late-timing"'));
    assert.deepEqual(headers, language === "ko" ? ["순위", "참가자", "정규 총점", "연장 판정", "상태"] : ["Rank", "Player", "Main total", "Overtime", "Status"]);
    assert.deepEqual(rows.map((row) => row.slice(0, 3)), [["1", "P01", "14"], ["1", "P02", "14"], ["1", "P03", "14"], ["4", "P04", "14"]]);
    for (let index = 0; index < four.length; index++) {
      assert.match(rows[index][3], new RegExp(`^${scores[four[index]]}(?:\\s|$)`));
      assert.match(rows[index][3], language === "ko" ? /25라운드/ : /Round 25/);
      assert.equal(rows[index][4], language === "ko" ? index === 3 ? "탈락" : "생존" : index === 3 ? "Eliminated" : "Safe");
    }
    assert.match(html, language === "ko" ? /연장전 점수는 정규 총점에 합산하지 않고 생존·탈락 판정에만 사용합니다/ : /Overtime scores are separate from main totals and decide survival/);
    const before = flagScoreTable(flagRender(steps, {language, frame: tiedMain.length}), language, false);
    assert.doesNotMatch(before.headers.join(" "), /연장 판정|Overtime/);
    assert.deepEqual(before.rows.map((row) => row.slice(0, 3)), four.map((player) => ["–", player, "14"]));
    assert.ok(before.rows.every((row) => row.at(-1) === (language === "ko" ? "경기 중" : "Playing")));
  });
  test(`${language}: narrowing overtime retains each player's last deciding score, including historical final-only tiebreaks`, () => {
    const first = {round: 25, players: four, slots: 3, scores: {P01: 5, P02: 4, P03: 4, P04: 4}};
    const next = {round: 26, players: four.slice(1), slots: 2, scores: {P02: 4, P03: 4, P04: 3}};
    const final = event("match_result", {ranking: four, ranking_groups: [["P01"], ["P02", "P03"], ["P04"]], scores: equalScores(14), survivors: four.slice(0, 3), eliminated: ["P04"], tiebreaks: [first, next]});
    const visibleRounds = [flagScoreEvent(first.round, first.scores, equalScores(14), true), flagScoreEvent(next.round, next.scores, equalScores(14), true)];
    for (const rounds of [visibleRounds, []]) {
      const {rows} = flagScoreTable(flagRender([...tiedMain, ...rounds, final], {language}), language);
      assert.deepEqual(rows.map((row) => row.slice(0, 3)), [["1", "P01", "14"], ["2", "P02", "14"], ["2", "P03", "14"], ["4", "P04", "14"]]);
      const expected = [[5, 25], [4, 26], [4, 26], [3, 26]];
      for (let index = 0; index < rows.length; index++) {
        assert.match(rows[index][3], new RegExp(`^${expected[index][0]}(?:\\s|$)`));
        assert.match(rows[index][3], new RegExp(language === "ko" ? `${expected[index][1]}라운드` : `Round ${expected[index][1]}`));
      }
    }
  });
  test(`${language}: Flags without overtime shows main totals and shared final ranks without an overtime column`, () => {
    const totals = {P01: 14, P02: 14, P03: 14, P04: 11};
    const final = event("match_result", {ranking: four, ranking_groups: [four.slice(0, 3), ["P04"]], scores: totals, survivors: four.slice(0, 3), eliminated: ["P04"], tiebreaks: []});
    const {headers, rows} = flagScoreTable(flagRender([...tiedMain, final], {language}), language);
    assert.deepEqual(headers, language === "ko" ? ["순위", "참가자", "정규 총점", "상태"] : ["Rank", "Player", "Main total", "Status"]);
    assert.deepEqual(rows.map((row) => row.slice(0, 3)), [["1", "P01", "14"], ["1", "P02", "14"], ["1", "P03", "14"], ["4", "P04", "11"]]);
  });
  test(`${language}: historical Flags and Rectangle setups retain their recorded player and survivor counts`, () => {
    const legacyPlayers = four.slice(0, 3);
    for (const [game, type, label] of [["만국기", "flag_setup", /top 2 of 3 players survive/], ["네모 세기", "rect_setup", /first 2 correct players survive; the other 1/]]) {
      const setup = event(type, {version: 1, players: legacyPlayers, priority: legacyPlayers, survivor_count: 2});
      const ended = event("match_result", {ranking: legacyPlayers, survivors: two, eliminated: ["P03"]});
      const html = render([setup, ended], `유배지 매치 ${game === "만국기" ? 6 : 7} · ${game}`, legacyPlayers, {language});
      assert.equal((html.match(/data-status="safe"/g) ?? []).length, 2);
      assert.equal((html.match(/data-status="eliminated"/g) ?? []).length, 1);
      if (language === "en") assert.match(html, label);
      else assert.match(html, game === "만국기" ? /3명 중 상위 2명이 생존/ : /2명이 생존하고 나머지 1명/);
    }
  });
  test(`${language}: Rectangle Counting shows the grid, buzzer and wrong-answer lock, resetting only the next question`, () => {
    const steps = [rectSetup, rectQuestion(), event("rect_window", {round: 1, question: 1, window: 1, eligible: four}), event("rect_buzz", {round: 1, question: 1, player: "P01", elapsed_ns: 123}), event("rect_attempt", {round: 1, question: 1, player: "P01", count: 19, correct: false})];
    const buzzing = rectRender(steps, {language, frame: 4});
    assert.match(buzzing, language === "ko" ? /버저!/ : /BUZZ!/);
    const wrong = rectRender(steps, {language});
    assert.match(wrong, /data-status="locked"/);
    assert.match(wrong, /RECT-1/);
    assert.match(wrong, /match-strategy/);
    assert.match(wrong, /rect-attempts/);
    assert.doesNotMatch(wrong, /match-talk/);
    const next = rectRender([...steps, event("rect_question_end", {round: 1, question: 1, count: 17, winner: null}), rectQuestion(2)], {language});
    assert.match(next, /RECT-2/);
    assert.doesNotMatch(next, /data-status="locked"/);
  });
  test(`${language}: Rectangle Counting keeps exactly two survivors and lowers the other two platforms`, () => {
    const steps = [rectSetup, rectQuestion(), event("rect_round_result", {round: 1, question: 1, winner: "P01", count: 17, rank: 1}), rectQuestion(2), event("rect_round_result", {round: 2, question: 2, winner: "P02", count: 12, rank: 2})];
    const policy = rectRender(steps, {language});
    assert.match(policy, language === "ko" ? /먼저 정답을 맞힌 2명이 생존하고 나머지 2명/ : /first 2 correct players survive; the other 2/);
    const html = rectRender([...steps, event("match_result", {ranking: four, ranking_groups: [["P01"], ["P02"], ["P03", "P04"]], survivors: two, eliminated: four.slice(2), scores: {P01: 1, P02: 1, P03: 0, P04: 0}})], {language});
    assert.equal((html.match(/data-status="safe"/g) ?? []).length, 2);
    assert.equal((html.match(/data-status="eliminated"/g) ?? []).length, 2);
  });
  test(`${language}: every Point Gomoku prefix renders its empty board before placement without future selections or private data`, () => {
    const steps = [...gomokuSteps, placement];
    const selectionFrame = gomokuSteps.findIndex((step) => step.events[0].msg_type === "gomoku_select") + 1;
    for (const view of ["operator", "public", "P01"]) {
      for (let frame = 0; frame <= gomokuSteps.length; frame++) {
        const html = gomokuRender(steps, {language, view, selected: "P02", frame});
        assert.match(html, /data-board-size="15"/, `${view}, frame ${frame}`);
        assert.doesNotMatch(html, /data-stone-player=|data-winning-line=/, `${view}, frame ${frame}`);
        assert.equal((html.match(/data-selected-point=/g) ?? []).length, frame < selectionFrame ? 0 : 3, `${view}, frame ${frame}`);
        const text = plainText(html);
        if (view === "public") assert.doesNotMatch(text, /991|992|771|772|111|222|333|112|223|334/);
        if (view === "P01") {
          assert.doesNotMatch(text, /992|772|112|223|334/);
          if (frame >= 4) assert.match(text, /991/);
          else assert.doesNotMatch(text, /991|771/);
          if (frame < 7) assert.doesNotMatch(text, /111|222|333/);
        }
      }
    }
  });
  test(`${language}: Point Gomoku fits a 15×15 board, colors stones clearly, and never publishes private bids or carry`, () => {
    const publicView = gomokuRender([...gomokuSteps, placement], {language});
    assert.match(publicView, /viewBox="0 0 620 620"/);
    assert.match(publicView, /data-board-size="15"/);
    assert.match(publicView, /data-selected-point="3"/);
    assert.match(publicView, /data-stone-player="P01"/);
    assert.match(publicView, /fill="#fff6dd"/);
    assert.match(publicView, /fill="#19202b"/);
    assert.doesNotMatch(plainText(publicView), /991|992|771|772|111|222|333|112|223|334/);
    const own = gomokuRender([...gomokuSteps, placement], {language, view: "P01", selected: "P02"});
    assert.match(own, /991/);
    assert.match(own, /111/);
    assert.doesNotMatch(plainText(own), /992|772|112|223|334/);
    const operator = gomokuRender([...gomokuSteps, placement], {language, view: "operator"});
    assert.match(operator, /991/); assert.match(operator, /992/);
    assert.match(operator, /111/); assert.match(operator, /112/);
    assert.match(publicView, /gomoku-bids/);
    assert.match(publicView, /match-strategy/);
  });
  test(`${language}: a Gomoku replay clears stones and selection and final result names the returnee and five Pieces`, () => {
    const drawnPlacement = structuredClone(placement);
    const data = JSON.parse(drawnPlacement.events[0].content);
    data.winning_lines = {P01: [[[1, 1], [2, 1], [3, 1], [4, 1], [5, 1]]]};
    drawnPlacement.events[0].content = JSON.stringify(data);
    const steps = [...gomokuSteps, drawnPlacement, event("gomoku_game_result", {game: 1, round: 1, winner: null, reason: "equal_fives", counts: {P01: 1, P02: 1}}), gameStart(2, "P02")];
    assert.match(gomokuRender(steps, {language, frame: 9}), /data-winning-line="1"/);
    const draw = gomokuRender(steps, {language});
    assert.doesNotMatch(draw, /data-stone-player=|data-selected-point=|data-winning-line=/);
    const html = gomokuRender([...steps, event("gomoku_finish", {winner: "P02", eliminated: ["P01"], pieces_awarded: {P01: 0, P02: 5}})], {language});
    assert.equal((html.match(/data-status="eliminated"/g) ?? []).length, 1);
    assert.match(html, /gomoku-returnee/);
    assert.match(html, language === "ko" ? /본선 복귀 · 피스 5개 획득/ : /Returns to the main match · Gains five Pieces/);
  });
}

test("reducers copy public payloads without puzzle solutions or mutation and defensive owner helpers reject cross-player selection", () => {
  const state = {};
  api.en.applyFlagEvent(state, "flag_setup", {players: four});
  const phase = {round: 1, stage: "answer", players: four, picture: picture("CHOICES"), solution: "DO-NOT-KEEP"};
  const original = structuredClone(phase);
  api.en.applyFlagEvent(state, "flag_phase", phase);
  api.en.applyFlagEvent(state, "flag_marks", {round: 1, player: "P02", marks: [24, 25]});
  api.en.applyFlagEvent(state, "flag_memory", {round: 1, player: "P02", memory: "NOT-YOURS"});
  assert.doesNotMatch(JSON.stringify(state), /DO-NOT-KEEP/);
  assert.deepEqual(phase, original);
  assert.equal(api.en.flagView(state, four, "P02", "P01").memory, null);
  assert.deepEqual(api.en.flagView(state, four, "P02", "P01").marks, []);
  state.gomokuBids = [{player: "P01", bids: [1, 2, 3]}, {player: "P02", bids: [2, 3, 4]}];
  assert.deepEqual(api.en.gomokuPrivateRows(state, two, "P02", "P01").map((r) => r.player), ["P01"]);
  assert.deepEqual(api.en.gomokuPrivateRows(state, two, "P02", "public"), []);
});

test("new English names and rules retain remembered-flags, negative rectangles, sealed bids, exact fives and draw policies", () => {
  assert.equal(api.en.gameTitle("유배지 매치 8 · 포인트 오목"), "Exile Match 8 · Point Gomoku");
  assert.match(api.en.rulesSummary("만국기 · 유배지 개인전", ""), /previously shown flags/);
  assert.doesNotMatch(api.en.rulesSummary("만국기 · 유배지 개인전", ""), /unseen|did not appear/);
  assert.match(api.en.rulesSummary("네모 세기 · 유배지 개인전", ""), /negative values|Negative values/);
  const rules = api.en.rulesSummary("포인트 오목 · 유배지 최후의 대결", "");
  for (const pattern of [/non-selector/, /rounded down/, /remain private/, /exact fives/, /fresh-board replay/, /five Pieces/]) assert.match(rules, pattern);
});

test("English rule summaries preserve recorded survivor counts while describing the corrected four-player defaults", () => {
  const rules = api.en.rulesSummary;
  const newFlags = rules("만국기 · 4인 개인전", "4명이 참가하며 정규·연장전 결과 상위 3명이 생존하고 최하위 1명은 탈락합니다.");
  assert.match(newFlags, /Four players compete, and the top three survive/);
  assert.doesNotMatch(newFlags, /six participants|top two survive/);
  assert.match(rules("만국기 · 유배지 개인전", "방송의 3인 경기에서는 상위 2명이 생존합니다."), /The top two survive/);
  assert.match(rules("네모 세기 · 4인 개인전", "두 명이 생존하면 끝나며, 남은 두 명은 탈락합니다."), /first two correct players survive; the other two are eliminated/);
  assert.match(rules("네모 세기 · 유배지 개인전", "남은 마지막 한 명이 탈락합니다."), /The last remaining player is eliminated/);
  for (const body of ["참가자 수보다 한 명 적은 인원이 완성하면 끝나고 남은 한 명이 탈락합니다.", "참가자보다 한 명 적은 인원이 완성하면 끝나고 남은 한 명이 탈락합니다."]) {
    const legacy = rules("대칭 퍼즐 · 유배지", body);
    assert.match(legacy, /exactly one player eliminated/);
    assert.doesNotMatch(legacy, /other two are eliminated/);
  }
  assert.match(rules("대칭 퍼즐 · 유배지", "참가자 4명 중 먼저 완성한 2명이 생존하고 남은 2명은 탈락합니다."), /first two to complete all three colors survive, and the other two are eliminated/);
  assert.match(rules("울타리 치기 · 4인 개인전", "먼저 올바른 고리를 제출한 3명은 순서대로 생존을 확정하고, 남은 1명은 탈락합니다."), /first three valid finishers survive and the last player is eliminated/);
  assert.match(rules("울타리 치기 · 4인 개인전", "먼저 올바른 고리를 제출한 2명은 순서대로 생존을 확정하고, 남은 2명은 탈락합니다."), /first two valid finishers survive and the other two players are eliminated/);
});

test("a new Gomoku round clears every old wallet before new private balances arrive", () => {
  const state = {};
  api.en.applyGomokuEvent(state, "gomoku_setup", {players: two, colors: {P01: "black", P02: "white"}});
  api.en.applyGomokuEvent(state, "gomoku_game", {game: 1, replay: 0, first_selector: "P01"});
  api.en.applyGomokuEvent(state, "gomoku_wallet", {game: 1, round: 1, player: "P01", available: 10, carry: 0});
  api.en.applyGomokuEvent(state, "gomoku_wallet", {game: 1, round: 1, player: "P02", available: 11, carry: 1});
  api.en.applyGomokuEvent(state, "gomoku_round", {game: 1, round: 2, selector: "P02"});
  assert.deepEqual(state.gomokuWallets, {});
  api.en.applyGomokuEvent(state, "gomoku_wallet", {game: 1, round: 2, player: "P01", available: 13, carry: 3});
  assert.equal(state.gomokuWallets.P01.available, 13);
  assert.equal(state.gomokuWallets.P02, undefined);
});
