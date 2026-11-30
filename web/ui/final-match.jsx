import React, {useState} from "react";
import {Tab, TabList} from "@astryxdesign/core/TabList";
import {Sprite} from "./scene.jsx";
import {isStrategy, MatchFeed, Table} from "./records.jsx";
import {tr} from "./locale.js";
import "./final-match.css";

export const finalKinds = ["card_janggi", "color_link", "equation_traffic_light"];
export function finalKindForTitle(title) {
  const number = title.match(/^7일차 결승 ([123])경기 · /)?.[1];
  return number ? finalKinds[Number(number) - 1] : title === "7일차 결승전 · FINAL MATCH" ? "card_janggi" : null;
}
export const finalName = (kind) => ({card_janggi: tr("카드 장기", "Card Janggi"), color_link: tr("컬러 링크", "Color Link"), equation_traffic_light: tr("수식 신호등", "Equation Traffic Light")})[kind] ?? kind;
const clone = (value) => structuredClone(value);
const isPrivate = (state, player, perspective = state.finalPerspective ?? "public") => perspective === "operator" || perspective === player;
const scoreText = (scores, players) => players.map((player) => `${player} ${scores?.[player] ?? 0}`).join(" : ");
const linkBoardName = (name) => /^viewer_round_[1-5]$/.test(name) ? tr(`게임판 ${name.at(-1)}`, `Board ${name.at(-1)}`) : ({cut_corners: tr("잘린 모서리", "Cut corners"), inner_gate: tr("안쪽 문", "Inner gate"), narrow_center: tr("좁은 중앙", "Narrow center"), four_posts: tr("네 기둥", "Four posts"), broken_edges: tr("끊어진 가장자리", "Broken edges")})[name] ?? name;
const roundText = (round) => tr(`${round}라운드`, `Round ${round}`);
const winnerText = (winner) => winner ? tr(`${winner} 승리`, `${winner} wins`) : tr("무승부 · 재경기", "Draw · Replay");

export function applyFinalEvent(state, type, data, event = {}) {
  if (!["final_", "janggi_", "link_", "signal_"].some((prefix) => type.startsWith(prefix))) return;
  const row = {...clone(data), step: event.step};
  state.finalHistory ??= [];
  state.finalHistory.push({type, ...row});
  if (type === "final_setup") {
    state.finalSetup = row;
    state.finalGames = [];
    state.finalScores = {...(data.scores ?? state.finalScores ?? Object.fromEntries(data.players.map((player) => [player, 0])))};
  }
  if (type === "final_game") {
    state.finalGame = row;
    state.finalScores = {...data.scores};
    state.finalRoundScores = Object.fromEntries(data.players.map((player) => [player, 0]));
    state.janggiSetup = state.janggiRound = state.janggiMove = state.janggiResult = null;
    state.janggiPieces = []; state.janggiCards = {}; state.janggiOrders = {};
    state.linkSetup = state.linkRound = state.linkTurn = state.linkProof = state.linkResult = null;
    state.linkPieces = []; state.linkRemaining = {};
    state.signalSetup = state.signalTurn = state.signalResult = null;
    state.signalDuel = null; state.signalSecrets = {}; state.signalReady = []; state.signalFeedback = {}; state.signalGuesses = {};
  }
  if (type === "final_game_result") {
    state.finalGames ??= [];
    state.finalGames.push(row);
    state.finalScores = {...data.scores};
    state.finalGameResult = row;
  }
  if (type === "final_game") state.finalGameResult = null;
  if (type === "final_finish") {state.finalFinish = row; state.finalScores = {...data.scores};}
  switch (type) {
    case "janggi_setup": state.janggiSetup = row; break;
    case "janggi_round":
      state.janggiRound = row; state.janggiPieces = clone(data.pieces ?? []);
      state.janggiCards = {}; state.janggiOrders = {}; state.janggiMove = state.janggiResult = null; state.janggiTurn = {player: data.first, turn: 1};
      state.finalRoundScores = {...data.scores}; break;
    case "janggi_order": state.janggiOrders ??= {}; state.janggiOrders[data.player] = row; break;
    case "janggi_card": state.janggiCards ??= {}; state.janggiCards[data.player] = row; break;
    case "janggi_move":
      state.janggiMove = row; state.janggiPieces = clone(data.pieces ?? []);
      state.janggiTurn = {player: state.finalSetup?.players.find((player) => player !== data.player), turn: data.turn + 1}; break;
    case "janggi_pass": state.janggiTurn = {player: state.finalSetup?.players.find((player) => player !== data.player), turn: data.turn + 1}; break;
    case "janggi_round_result":
      state.janggiResult = row; state.finalRoundScores = {...data.scores};
      if (Array.isArray(data.pieces)) state.janggiPieces = clone(data.pieces); break;
    case "link_setup": state.linkSetup = row; break;
    case "link_round":
      state.linkRound = row; state.linkPieces = clone(data.pieces ?? []);
      state.linkTurn = state.linkProof = state.linkResult = state.linkChallenge = null;
      state.linkRemaining = {}; state.finalRoundScores = {...data.scores}; break;
    case "link_turn": state.linkTurn = row; state.linkRemaining = clone(data.remaining ?? {}); break;
    case "link_placement": state.linkPieces = clone(data.pieces ?? []); state.linkRemaining = clone(data.remaining ?? {}); state.linkProof = null; break;
    case "link_challenge": state.linkChallenge = row; break;
    case "link_proof": state.linkProof = row; if (Array.isArray(data.pieces)) state.linkPieces = clone(data.pieces); break;
    case "link_round_result": state.linkResult = row; state.finalRoundScores = {...data.scores}; break;
    case "signal_setup": state.signalSetup = row; break;
  }
  if (type.startsWith("signal_") && data.duel != null && data.duel !== state.signalDuel) {
    state.signalDuel = data.duel;
    state.signalSecrets = {}; state.signalReady = []; state.signalFeedback = {}; state.signalGuesses = {};
    state.signalResult = state.signalTurn = null;
  }
  switch (type) {
    case "signal_secret": state.signalSecrets[data.player] = row; break;
    case "signal_ready": state.signalReady = [...new Set([...state.signalReady, data.player])]; break;
    case "signal_turn": state.signalTurn = row; state.signalGuesses = {}; state.signalFeedback = {}; break;
    case "signal_guess": state.signalGuesses[data.player] = row; break;
    case "signal_feedback": state.signalFeedback[data.player] = row; break;
    case "signal_round_result": state.signalResult = row; state.finalRoundScores = {...data.scores}; break;
  }
}

export function finalChapterOptions(events, frame) {
  return events.slice(0, frame).flatMap((event, index) => {
    if (event.visible_to !== "all") return [];
    const type = event.msg_type;
    if (!["final_setup", "final_game", "janggi_round", "link_round", "signal_turn", "final_game_result", "final_finish"].includes(type)) return [];
    const data = event.data ?? JSON.parse(event.content);
    const label = ["final_setup", "final_game", "janggi_round", "link_round", "signal_turn"].includes(type) ? finalEventText(type, data) :
      type === "final_game_result" ? tr(`${data.game}경기 결과`, `Game ${data.game} result`) : type === "final_finish" ? tr("최종 결과", "Final result") : null;
    return label ? [{value: String(index + 1), label}] : [];
  });
}

const cardNames = {rat: tr("쥐", "Rat"), horse: tr("말", "Horse"), monkey: tr("원숭이", "Monkey"), elephant: tr("코끼리", "Elephant"), giraffe: tr("기린", "Giraffe")};
export function finalEventText(type, data) {
  switch (type) {
    case "final_setup": return tr("결승 3전 2선승 · 피스 혜택 없음", "Final · Best of three · No Piece benefit");
    case "final_game": return tr(`${data.game}경기 · ${finalName(data.kind)}`, `Game ${data.game} · ${finalName(data.kind)}`);
    case "final_game_result": return `${finalName(data.kind)} · ${winnerText(data.winner)}`;
    case "final_finish": return tr(`우승 ${data.winner} · 준우승 ${data.runner_up}`, `Champion ${data.winner} · Runner-up ${data.runner_up}`);
    case "janggi_setup": return tr("5×6 장기판 · 카드 5장 순서 결정", "5×6 board · Order five movement cards");
    case "janggi_round": return `${roundText(data.round)}${data.replay ? tr(` · 재경기 ${data.replay}`, ` · Replay ${data.replay}`) : ""} · ${tr("선공", "First")} ${data.first}`;
    case "janggi_order": return `${data.player} · ${tr("내 남은 카드 순서", "Own remaining card order")} · ${(data.cards ?? []).map((card) => cardNames[card] ?? card).join(" → ")}`;
    case "janggi_card": return `${data.player} · ${cardNames[data.card] ?? data.card} · ${tr(`남은 카드 ${data.remaining}장`, `${data.remaining} cards remaining`)}`;
    case "janggi_move": return `${data.player} · ${data.piece} · ${data.from?.join(",")} → ${data.to?.join(",")}${data.captured ? tr(` · ${data.captured} 잡음`, ` · Captures ${data.captured}`) : ""}${data.timeout ? tr(` · 시간 초과, ${data.controller} 대리 이동`, ` · Timeout, moved by ${data.controller}`) : ""}`;
    case "janggi_pass": return `${data.player} · ${cardNames[data.card] ?? data.card} · ${tr("이동 불가·카드 소비", "No legal move · Card spent")}`;
    case "janggi_round_result": return `${roundText(data.round)} · ${winnerText(data.winner)} · ${finalReason(data.reason)}`;
    case "link_setup": return tr("컬러 링크 · 모든 색 연결 · 3라운드 선승", "Color Link · Connect every color · First to three rounds");
    case "link_round": return `${roundText(data.round)} · ${linkBoardName(data.name) ?? tr("새 게임판", "New board")} · ${tr("선공", "First")} ${data.first}`;
    case "link_turn": return `${data.player} · ${tr(`${data.required}개 배치`, `Place ${data.required} piece${data.required === 1 ? "" : "s"}`)}`;
    case "link_placement": return `${data.player} · ${(data.placed ?? []).map(({color, x, y}) => `${color} (${x},${y})`).join(" · ")}`;
    case "link_challenge": return tr(`${data.challenger} 해결 불가 선언 · ${data.defender} 연결 증명`, `${data.challenger} challenges · ${data.defender} must prove the paths`);
    case "link_proof": return `${data.player} · ${data.valid ? tr("모든 연결 성공", "All paths valid") : tr("연결 실패", "Paths invalid")} · ${finalReason(data.reason)}`;
    case "link_round_result": return `${roundText(data.round)} · ${winnerText(data.winner)} · ${finalReason(data.reason)}`;
    case "signal_setup": return tr("수식 신호등 · 9칸 수식 추리", "Equation Traffic Light · Deduce a nine-symbol equation");
    case "signal_secret": return `${data.player} · ${tr("내 비밀 수식", "Own secret equation")} ${data.equation}`;
    case "signal_ready": return `${data.player} · ${tr("비밀 수식 준비 완료", "Secret equation ready")}`;
    case "signal_turn": return tr(`대결 ${data.duel} · ${data.turn}턴 · 동시 추리`, `Duel ${data.duel} · Turn ${data.turn} · Simultaneous guesses`);
    case "signal_guess": return `${data.player} · ${tr("내 추측", "Own guess")} ${data.guess}`;
    case "signal_feedback": return `${data.player} · ${data.guess} · ${(data.colors ?? []).map((color) => ({green: "●", yellow: "◆", red: "×"})[color] ?? "?").join(" ")}`;
    case "signal_round_result": return data.tied ? tr("같은 턴에 두 명 정답 · 새 수식으로 재대결", "Both correct on the same turn · Replay with new equations") : winnerText(data.winner);
  }
}

export function finalReason(reason) {
  return ({connected: tr("모든 경로 연결 성공", "All paths connected"), occupied_endpoint: tr("다른 색 말과 경로 충돌", "Path crosses another color endpoint"), capture_king: tr("왕 포획", "King captured"), enter_home: tr("상대 본진 도달", "Opponent home reached"), threefold_repetition: tr("동일 국면 세 번 · 재경기", "Threefold repetition · Replay"), placement_timeout: tr("배치 시간 초과", "Placement timed out"), proof_timeout: tr("증명 시간 초과", "Proof timed out"), missing_colors: tr("일부 색 경로 누락", "Missing color paths"), blocked_or_overlap: tr("막힌 칸·경로 겹침", "Blocked cell or overlapping paths"), not_adjacent: tr("직교 인접 조건 위반", "Non-adjacent path cells"), wrong_endpoints: tr("색 끝점 불일치", "Wrong color endpoints"), king_capture: tr("왕 포획", "King captured"), king_captured: tr("왕 포획", "King captured"), home: tr("상대 본진 도달", "Opponent home reached"), home_reached: tr("상대 본진 도달", "Opponent home reached"), no_moves: tr("합법 이동 없음", "No legal moves"), repetition: tr("반복 국면", "Repeated position"), turn_limit: tr("턴 제한", "Turn limit"), proof_failed: tr("연결 증명 실패", "Proof failed"), proof_valid: tr("연결 증명 성공", "Proof accepted"), invalid_path: tr("유효하지 않은 연결", "Invalid path"), valid: tr("유효한 연결", "Valid paths"), timeout: tr("시간 초과", "Timeout"), all_connected: tr("모든 색 연결", "All colors connected")})[reason] ?? (reason ? String(reason).replaceAll("_", " ") : "");
}

export function finalActionText(phase, action) {
  if (phase === "link_first") return action === "second" ? tr("후공 선택", "Choose second") : tr("선공 선택", "Choose first");
  let move; try {move = JSON.parse(action);} catch {return action;}
  if (phase === "janggi_order") return tr("내 카드 순서 제출", "Submit own card order");
  if (phase === "signal_secret") return tr("비밀 수식 제출", "Submit secret equation");
  if (phase === "signal_guess") return tr("수식 추측 제출", "Submit equation guess");
  if (["janggi_move", "janggi_penalty"].includes(phase) && move?.piece) return `${move.piece} → (${move.to?.join(",")})`;
  if (Array.isArray(move?.place)) return move.place.map(({color, x, y}) => `${color} (${x},${y})`).join(" · ");
  if (move?.challenge || move?.type === "challenge") return tr("해결 불가 선언", "Challenge solvability");
  if (move?.paths || move?.type === "prove") return tr("모든 색 연결 증명 제출", "Submit all color paths");
  if (move?.type === "pass") return tr("패스", "Pass");
  return action;
}

const boardColors = ["#ffb1ab", "#9dd6ff"];
const janggiDirections = [[0, -1], [1, 0], [0, 1], [-1, 0]];
const janggiDiagonals = [[-1, -1], [1, -1], [1, 1], [-1, 1]];
const janggiMovement = {
  rat: {steps: janggiDirections, label: () => tr("상하좌우 1칸", "1 orthogonal cell")},
  horse: {steps: [[-2, -1], [-1, -2], [1, -2], [2, -1], [2, 1], [1, 2], [-1, 2], [-2, 1]], jump: true, label: () => tr("L자 점프", "L-shaped jump")},
  monkey: {steps: [...janggiDirections, ...janggiDiagonals], label: () => tr("주변 8방향 1칸", "1 cell in 8 directions")},
  elephant: {steps: [...janggiDiagonals, ...janggiDiagonals.map(([x, y]) => [x * 2, y * 2])], label: () => tr("대각선 1~2칸", "1–2 diagonal cells"), note: () => tr("중간 말 통과 불가", "Cannot cross pieces")},
  giraffe: {steps: janggiDirections.map(([x, y]) => [x * 2, y * 2]), jump: true, label: () => tr("상하좌우 2칸 점프", "Jump 2 orthogonal cells")},
};

export function JanggiMovementDiagram({card, color = "#f4d59b"}) {
  const movement = janggiMovement[card];
  if (!movement) return null;
  return <g className="janggi-movement" role="img" aria-label={`${cardNames[card]} · ${movement.label()}`} data-movement-card={card} data-move-mode={movement.jump ? "jump" : "walk"}>
    <title>{`${cardNames[card]} · ${movement.label()}${movement.note ? ` · ${movement.note()}` : ""}`}</title>
    {Array.from({length: 25}, (_, i) => <rect key={i} x={(i % 5 - 2) * 20 - 9} y={(Math.floor(i / 5) - 2) * 20 - 9} width="18" height="18" fill="#1a2530" stroke="#435263" />)}
    {movement.steps.map(([dx, dy]) => {
      const x = dx * 20, y = dy * 20;
      const bend = card === "horse" ? Math.abs(dx) === 2 ? [x, 0] : [0, y] : [0, 0];
      return <polyline key={`${dx},${dy}`} points={`0,0 ${bend.join(",")} ${x},${y}`} fill="none" stroke={color} strokeWidth="2" strokeDasharray={movement.jump ? "3 3" : undefined} opacity=".7" />;
    })}
    {movement.steps.map(([dx, dy]) => {
      const x = dx * 20, y = dy * 20;
      const vx = card === "horse" && Math.abs(dy) === 2 ? x : card === "horse" ? 0 : x;
      const vy = card === "horse" && Math.abs(dx) === 2 ? y : card === "horse" ? 0 : y;
      const length = Math.hypot(vx, vy), ux = vx / length, uy = vy / length;
      return <g key={`${dx},${dy}`} data-move-dx={dx} data-move-dy={dy}>
        <rect x={x - 8} y={y - 8} width="16" height="16" fill={color} />
        <path d={`M${x + ux * 5},${y + uy * 5} L${x - ux * 4 - uy * 4},${y - uy * 4 + ux * 4} L${x - ux * 4 + uy * 4},${y - uy * 4 - ux * 4}Z`} fill="#18212b" />
      </g>;
    })}
    <circle data-move-origin="true" r="6" fill="#f7efd7" stroke="#18212b" strokeWidth="2" />
  </g>;
}

function JanggiBoard({state, players}) {
  const move = state.janggiMove;
  return <g data-final-board="card_janggi" data-board-size="5x6">
    <rect x="188" y="64" width="264" height="314" fill="#c59c62" stroke="#f4d59b" strokeWidth="4" />
    {Array.from({length: 30}, (_, i) => {const x = i % 5 + 1, y = Math.floor(i / 5) + 1, left = 190 + (x - 1) * 52, top = 66 + (y - 1) * 52; return <g key={i}>
      <rect x={left} y={top} width="52" height="52" fill={(x + y) % 2 ? "#be965f" : "#d5b078"} stroke="#80643f" />
      {(x === 3 && (y === 1 || y === 6)) && <path d={`M${left + 12} ${top + 12}l28 28m0-28l-28 28`} stroke="#8c493e" strokeWidth="3" />}
      {move?.to?.[0] === x && move?.to?.[1] === y && <rect x={left + 3} y={top + 3} width="46" height="46" fill="none" stroke="#fbf4c9" strokeWidth="3" />}
    </g>;})}
    {Array.from({length: 5}, (_, i) => <text key={i} x={216 + i * 52} y="397" className="final-coordinate">{i + 1}</text>)}
    {Array.from({length: 6}, (_, i) => <text key={i} x="174" y={98 + i * 52} className="final-coordinate">{i + 1}</text>)}
    {(state.janggiPieces ?? []).map((piece) => {const x = 216 + (piece.x - 1) * 52, y = 92 + (piece.y - 1) * 52, index = players.indexOf(piece.player); return <g key={piece.id} data-janggi-piece={piece.id} data-piece-owner={piece.player}>
      <title>{`${piece.player} · ${piece.kind === "king" ? tr("왕", "King") : tr("졸", "Pawn")} · (${piece.x},${piece.y})`}</title>
      <path d={`M${x - 16} ${y - 21}h32l7 7v28l-7 7h-32l-7-7v-28z`} fill={boardColors[index] ?? "#eee"} stroke="#3e3027" strokeWidth="3" />
      <text x={x} y={y + 6} className="final-piece-letter">{piece.kind === "king" ? "K" : "P"}</text>
    </g>;})}
    {players.map((player, i) => {const card = state.janggiCards?.[player]; return <g key={player}>
      <rect x={i ? 472 : 22} y="90" width="146" height="274" fill="#263341" stroke={boardColors[i]} strokeWidth="3" />
      <text x={i ? 545 : 95} y="115" className="final-board-label">{player}</text>
      <text x={i ? 545 : 95} y="144" className="final-card-name" data-current-card={card?.card}>{card ? cardNames[card.card] ?? card.card : "?"}</text>
      <g transform={`translate(${i ? 545 : 95},210)`}><JanggiMovementDiagram card={card?.card} color={boardColors[i]} /></g>
      {janggiMovement[card?.card] && <>
        <text x={i ? 545 : 95} y="286" className="final-movement-label">{janggiMovement[card.card].label()}</text>
        {janggiMovement[card.card].note && <text x={i ? 545 : 95} y="304" className="final-movement-label">{janggiMovement[card.card].note()}</text>}
      </>}
      <text x={i ? 545 : 95} y="340" className="final-board-small">{card ? tr(`${card.remaining}장 남음`, `${card.remaining} left`) : tr("공개 대기", "Awaiting reveal")}</text>
    </g>;})}
  </g>;
}

const linkPalette = ["#ef6570", "#57baf0", "#f7ca57", "#80cb75", "#ba87ed", "#f39653", "#6dd3c6", "#ed8cc3", "#d8dd78", "#8299ef", "#cfa17b", "#79bfa1", "#f0aba5", "#adadce", "#1e2631", "#fcfcf4"];
const linkColor = (color) => linkPalette[Math.max(0, [..."ABCDEFGHIJKLMNXY"].indexOf(color))];
export function linkBoardLayout(round) {
  const width = round?.width ?? Math.max(7, ...(round?.cells ?? []).map(([x]) => x));
  const height = round?.height ?? Math.max(7, ...(round?.cells ?? []).map(([, y]) => y));
  const size = Math.min(44, Math.floor(480 / width), Math.floor(352 / height));
  const left = Math.floor((640 - width * size) / 2), top = 52 + Math.floor((352 - height * size) / 2);
  return {width, height, size, left, top, point: ([x, y]) => [left + (x - .5) * size, top + (y - .5) * size]};
}
function LinkBoard({state}) {
  const round = state.linkRound;
  if (!round) return <g data-final-board="color_link"><text x="320" y="230" className="final-board-label">{tr("게임판 공개 대기", "Awaiting board reveal")}</text></g>;
  const cells = round?.cells ?? [], fixed = round?.fixed ?? [];
  const {width, height, size, left, top, point} = linkBoardLayout(round);
  const radius = Math.floor(size * .32), fontSize = Math.min(18, Math.floor(size * .43));
  const chips = new Map([...fixed, ...(state.linkPieces ?? [])].map((piece) => [`${piece.x},${piece.y}`, piece]));
  return <g data-final-board="color_link" data-board-name={round?.name} data-board-width={width} data-board-height={height}>
    <rect x={left - 4} y={top - 4} width={width * size + 8} height={height * size + 8} fill="#222c35" stroke="#6d7881" strokeWidth="3" />
    {cells.map((cell) => {const [x, y] = point(cell); return <rect key={cell.join(",")} data-link-cell={cell.join(",")} x={x - size / 2 + 1} y={y - size / 2 + 1} width={size - 2} height={size - 2} fill="#454f59" stroke="#6a7680" />;})}
    {Object.entries(state.linkProof?.valid ? state.linkProof.paths ?? {} : {}).map(([color, path]) => <g key={color}><polyline points={path.map((cell) => point(cell).join(",")).join(" ")} fill="none" stroke={color === "X" ? "#f7e4ab" : "#17222d"} strokeWidth={Math.max(7, size * .27)} strokeLinejoin="round" /><polyline data-link-path={color} points={path.map((cell) => point(cell).join(",")).join(" ")} fill="none" stroke={linkColor(color)} strokeWidth={Math.max(4, size * .17)} strokeLinejoin="round" /></g>)}
    {[...chips.values()].map((piece) => {const [x, y] = point([piece.x, piece.y]); const locked = fixed.some((p) => p.x === piece.x && p.y === piece.y); return <g key={`${piece.x},${piece.y}`} data-link-piece={piece.color} data-link-position={`${piece.x},${piece.y}`} data-fixed={locked || undefined}>
      <title>{`${piece.color} · (${piece.x},${piece.y})${locked ? tr(" · 고정", " · Fixed") : ""}`}</title>
      <circle cx={x} cy={y} r={radius} fill={linkColor(piece.color)} stroke={piece.color === "X" ? "#f7e4ab" : "#101b25"} strokeWidth="2" />
      {locked && <circle cx={x} cy={y} r={radius + 3} fill="none" stroke="#f7e4ab" strokeWidth="2" />}
      <text x={x} y={y + fontSize * .34} style={{fontSize}} className={`final-link-glyph${piece.color === "X" ? " final-light-glyph" : ""}`}>{piece.color}</text>
    </g>;})}
    {Array.from({length: width}, (_, i) => <text key={i} data-link-column={i + 1} x={point([i + 1, 1])[0]} y={top + height * size + 19} className="final-coordinate">{i + 1}</text>)}
    {Array.from({length: height}, (_, i) => <text key={i} data-link-row={i + 1} x={left - 17} y={point([1, i + 1])[1] + 4} className="final-coordinate">{i + 1}</text>)}
  </g>;
}

const signalFills = {green: "#8bdb99", yellow: "#f4d16d", red: "#ed9992"};
const signalMarks = {green: "●", yellow: "◆", red: "×"};
function EquationCells({text, colors, y, player, secret = false}) {
  return <g data-signal-player={player} data-signal-secret={secret || undefined} data-signal-value={text ?? undefined}>
    {Array.from({length: 9}, (_, i) => <g key={i}>
      <rect x={91 + i * 52} y={y} width="46" height="47" fill={colors?.[i] ? signalFills[colors[i]] : "#273747"} stroke={colors?.[i] ? "#28323c" : "#73818e"} strokeWidth="2" />
      <text x={114 + i * 52} y={y + 29} className={colors?.[i] ? "final-equation-symbol final-feedback-ink" : "final-equation-symbol"}>{text?.[i] ?? "?"}</text>
      {colors?.[i] && <text x={114 + i * 52} y={y + 43} className="final-signal-mark">{signalMarks[colors[i]]}</text>}
    </g>)}
  </g>;
}
export function finalSignalView(state, player, perspective = state.finalPerspective ?? "public") {
  const own = isPrivate(state, player, perspective);
  return {secret: state.signalResult?.secrets?.[player] ?? (own ? state.signalSecrets?.[player]?.equation : null), feedback: own ? state.signalFeedback?.[player] : null, guess: own ? state.signalGuesses?.[player]?.guess : null};
}
function SignalBoard({state, players}) {
  return <g data-final-board="equation_traffic_light">
    {players.map((player, i) => {const view = finalSignalView(state, player), y = 69 + i * 172; return <g key={player}>
      <text x="88" y={y} className="final-equation-owner">{player} · {view.secret ? tr("비밀 수식", "Secret equation") : state.signalReady?.includes(player) ? tr("준비 완료 · 수식 비공개", "Ready · Secret hidden") : tr("수식 준비 중", "Preparing equation")}</text>
      <EquationCells text={view.secret} y={y + 12} player={player} secret />
      <text x="88" y={y + 85} className="final-equation-owner">{view.feedback ? tr(`${view.feedback.turn}턴 · 내 추측과 신호`, `Turn ${view.feedback.turn} · Own guess and feedback`) : view.guess ? tr("내 추측 · 동시 판정 대기", "Own guess · Awaiting simultaneous verdict") : tr("추측·피드백 비공개", "Guesses and feedback are private")}</text>
      <EquationCells text={view.feedback?.guess ?? view.guess} colors={view.feedback?.colors} y={y + 96} player={player} />
    </g>;})}
    <text x="320" y="422" className="final-board-small">{tr("● 위치·기호 일치   ◆ 기호만 일치   × 없는 기호", "● Correct position   ◆ Elsewhere   × Absent")}</text>
  </g>;
}

function currentPhase(state) {
  if (state.finalFinish) return finalEventText("final_finish", state.finalFinish);
  if (state.finalGameResult) return finalEventText("final_game_result", state.finalGameResult);
  const latest = state.finalHistory?.at(-1);
  return latest ? finalEventText(latest.type, latest) : tr("결승 준비 · 3전 2선승", "Final setup · Best of three");
}
export function FinalScene({state, players, selected, onChoose}) {
  const kind = state.finalGame?.kind ?? state.initialFinalKind ?? "card_janggi";
  return <section className="final-arena pixel-frame" aria-label={tr("결승전 게임판", "Final Match game board")}>
    <svg className="final-board" viewBox="0 0 640 450" role="img" aria-label={finalName(kind)} shapeRendering="crispEdges">
      <rect width="640" height="450" fill="#18212b" />
      <path d="M10 10H630V440H10Z" fill="none" stroke="#7d7056" strokeWidth="6" />
      <path d="M24 37H616M24 433H616" stroke="#4a4f52" strokeWidth="3" />
      <text x="320" y="29" className="final-room-title">{finalName(kind)}</text>
      {kind === "card_janggi" ? <JanggiBoard state={state} players={players} /> : kind === "color_link" ? <LinkBoard state={state} /> : <SignalBoard state={state} players={players} />}
    </svg>
    <div className="final-cast">{players.map((player, i) => <button key={player} type="button" className="final-player-token" data-player={player} data-champion={state.finalFinish?.winner === player || undefined} aria-pressed={selected === player} onClick={() => onChoose(player)}>
      <Sprite player={player} /><span style={{color: boardColors[i]}}>{player}</span><strong>{state.finalFinish ? state.finalFinish.winner === player ? tr("우승", "CHAMPION") : tr("준우승", "RUNNER-UP") : tr("결승 진출자", "FINALIST")}</strong>
    </button>)}</div>
  </section>;
}

const finalRules = () => tr("두 결승 진출자가 카드 장기, 컬러 링크, 수식 신호등을 차례로 겨룹니다. 세 경기 중 두 경기를 먼저 이기면 우승하며, 피스에 따른 혜택은 없습니다. 카드 장기는 2라운드, 컬러 링크는 3라운드를 먼저 이기면 해당 경기 승리입니다. 수식 신호등은 상대의 9칸 수식을 먼저 맞히면 승리하며, 같은 턴에 함께 맞히면 새 수식으로 재대결합니다.", "The two finalists play Card Janggi, Color Link and Equation Traffic Light in order. The first to win two games is champion, with no benefit from Pieces. Card Janggi requires two round wins; Color Link requires three. In Equation Traffic Light, the first to deduce the opponent’s nine-symbol equation wins; both correct on the same turn starts a fresh duel.");
export function FinalStage({state, players}) {
  const game = state.finalGame, kind = game?.kind ?? state.initialFinalKind, finish = state.finalFinish;
  return <div className="final-stage"><h2>{kind ? finalName(kind) : tr("결승전", "FINAL MATCH")}</h2>
    <p className="final-phase" role="status">{currentPhase(state)}</p>
    <Table caption={tr("시리즈 승수", "Series wins")} headers={[tr("참가자", "Player"), tr("경기 승수", "Games won"), tr("현재 라운드 승수", "Current round wins")]} rows={players.map((player) => [player, state.finalScores?.[player] ?? 0, kind === "equation_traffic_light" ? "–" : state.finalRoundScores?.[player] ?? 0])} />
    {finish ? <div className="final-champion" data-champion={finish.winner}><span>{tr("최종 우승", "CHAMPION")}</span><strong>{finish.winner}</strong><span>{tr("준우승", "Runner-up")} · {finish.runner_up}</span><b>{scoreText(finish.scores, players)}</b>
      {(state.finalGame?.game === 2 || (state.finalGames?.length ?? 0) === 2) && <p>{tr("두 경기 선승으로 3경기는 진행하지 않습니다.", "Two wins secured · Game 3 is not played.")}</p>}
    </div> : null}
    {kind === "card_janggi" && <div className="final-private-orders">{players.filter((player) => isPrivate(state, player) && state.janggiOrders?.[player]).map((player) => <p key={player}>{finalEventText("janggi_order", state.janggiOrders[player])}</p>)}<p className="muted">{tr("공개된 현재 카드로만 이동 · 다음 카드 순서는 비공개", "Move with the current public card · Upcoming order stays private")}</p></div>}
    {kind === "color_link" && <div className="final-link-stock" aria-label={tr("남은 색 조각", "Remaining color pieces")}>{Object.entries(state.linkRemaining ?? {}).map(([color, count]) => <span key={color} style={{"--link-color": linkColor(color)}}><b style={{color: color === "X" ? "#fff" : "#14212c"}}>{color}</b> ×{count}</span>)}</div>}
    {kind === "equation_traffic_light" && <p className="muted">{tr("각자 비밀 수식과 내 추측 신호만 확인 · 대결 종료 후 두 수식 공개", "See your own secret and guess feedback · Both secrets reveal when the duel ends")}</p>}
    {!state.finalSetup && <p className="final-rules">{finalRules()}</p>}
    {state.finalSetup && <details className="final-rule-details"><summary>{tr("경기 규칙", "Game rules")}</summary><p>{finalRules()}</p>{kind === "card_janggi" && <p>{tr("쥐: 상하좌우 1칸 · 말: L자 점프 · 원숭이: 모든 방향 1칸 · 코끼리: 대각선 1~2칸, 중간 말 통과 불가 · 기린: 상하좌우 2칸 점프. 왕을 잡거나 내 왕이 상대 본진에 도달하면 승리합니다.", "Rat: one orthogonal cell · Horse: L-shaped jump · Monkey: one cell in any direction · Elephant: one or two diagonal cells, without crossing pieces · Giraffe: jump two orthogonal cells. Capture the enemy king or enter its home with your king.")}</p>}</details>}
  </div>;
}

export function FinalRecords({state, replay}) {
  const [tab, setTab] = useState("all");
  const events = (state.feed ?? []).filter((event) => (!replay.selected || event.agent_name === replay.selected || event.data?.player === replay.selected || Array.isArray(event.visible_to) && event.visible_to.includes(replay.selected)) && (tab !== "strategy" || isStrategy(event)));
  return <section className="caption final-records" aria-label={tr("결승 참가자 기록과 전략", "Finalist records and strategy")}>
    <div className="final-record-players"><button type="button" aria-pressed={!replay.selected} onClick={() => replay.choosePlayer("")}>{tr("전체", "All")}</button>{replay.match.players.map((player) => <button key={player} type="button" aria-pressed={replay.selected === player} onClick={() => replay.choosePlayer(player)}>{player}</button>)}</div>
    <TabList role="tablist" aria-label={tr("기록 종류", "Log categories")} size="sm" value={tab} onChange={setTab} hasDivider>
      <Tab id="match-all" value="all" label={tr("참가자 기록", "Player records")} panelId="final-record-panel" />
      <Tab id="match-strategy" value="strategy" label={tr("전략 메모", "Strategy notes")} panelId="final-record-panel" />
    </TabList><div id="final-record-panel" role="tabpanel" tabIndex={0} aria-labelledby={`match-${tab}`}>
      <MatchFeed events={events.slice(-100)} onSeek={replay.seek} unit="번째 기록" emptyText={tab === "strategy" ? tr("이 시점에 볼 수 있는 전략 메모가 없어요.", "No strategy notes are visible at this point.") : undefined} />
    </div>
  </section>;
}

export function FinalHistoryList({rows, replay}) {
  return rows.length ? <ol className="final-history">{rows.map((row) => <li key={row.step}><button type="button" onClick={() => replay.seek(row.step)}><strong>{finalEventText(row.type, row)}</strong><span>{row.scores ? scoreText(row.scores, replay.match.players) + " · " : ""}{tr(`${row.step}번째 기록`, `Event ${row.step}`)}</span></button></li>).reverse()}</ol> : <p className="empty">{tr("이 시점에 공개된 기록이 없어요.", "No records are available at this point.")}</p>;
}

export function FinalInformation({state, replay}) {
  const [tab, setTab] = useState("games");
  const history = state.finalHistory ?? [];
  const types = {games: ["final_game", "final_game_result", "final_finish"], rounds: ["janggi_round", "janggi_round_result", "link_round", "link_round_result", "signal_round_result"], boards: ["janggi_move", "janggi_pass", "link_placement", "link_challenge", "link_proof", "signal_guess", "signal_feedback"]};
  const rows = history.filter((row) => types[tab].includes(row.type));
  return <aside className="caption final-information" aria-label={tr("결승 경기와 라운드 기록", "Final games and round history")}>
    <TabList role="tablist" aria-label={tr("결승 기록 종류", "Final history tabs")} value={tab} onChange={setTab} size="sm" hasDivider>
      <Tab id="final-games" value="games" label={tr("경기·승수", "Games and wins")} panelId="final-history-panel" />
      <Tab id="final-rounds" value="rounds" label={tr("라운드", "Rounds")} panelId="final-history-panel" />
      <Tab id="final-boards" value="boards" label={tr("수·연결·추측", "Moves, paths, guesses")} panelId="final-history-panel" />
    </TabList>
    <div id="final-history-panel" role="tabpanel" tabIndex={0} aria-labelledby={`final-${tab}`}>
      <FinalHistoryList rows={rows} replay={replay} />
    </div>
  </aside>;
}
