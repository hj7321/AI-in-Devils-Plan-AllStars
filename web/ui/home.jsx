import React, { useEffect, useLayoutEffect, useRef, useState } from "react";
import { caseTitle, gameOrder } from "./cases.js";
import { drawSet, setHeight, setPoint, setWidth } from "./floor.js";
import { fetchCases } from "./replay.js";
import { Sprite } from "./scene.jsx";
import { InfoNav } from "./info-pages.jsx";
import { LoadingStatus } from "./loading-status.jsx";
import { gameTitle, href, language, siteTitle, tr } from "./locale.js";

const games = [
  {
    session: "1일차 메인 매치",
    category: "main",
    rosterId: "either_or",
    name: "양자택일",
    players: tr("16명", "16 players"),
    description: tr(
      "아홉 번의 선택으로 승점과 생존이 갈린다.",
      "Nine choices determine who scores and who survives.",
    ),
  },
  {
    session: "1일차 감옥 매치",
    category: "prison",
    rosterId: "heavy_13",
    name: "무거운 13",
    players: tr("7명", "7 players"),
    description: tr(
      "큐브가 쌓일수록 벌점을 피하기 어려워진다.",
      "As the cubes stack up, penalty points get harder to avoid.",
    ),
  },
  {
    session: "2일차 메인 매치",
    category: "main",
    rosterId: "mystery_stock_market",
    name: "미스터리 거래소",
    players: tr("12명", "12 players"),
    description: tr(
      "단서로 시세를 읽고, 거래로 자산을 불린다.",
      "Read the clues, anticipate prices, and trade to grow your portfolio.",
    ),
  },
  {
    session: "2일차 감옥 매치",
    category: "prison",
    rosterId: "russian_roulette",
    name: "러시안 룰렛",
    players: tr("6명", "6 players"),
    description: tr(
      "공개된 단서와 각자 확인한 정보로 다음 칸을 추리한다.",
      "Use public clues and private observations to work out what comes next.",
    ),
  },
  {
    session: "3일차 메인 매치",
    category: "main",
    rosterId: "gem_exchange",
    name: "보석 암시장",
    players: tr("9명", "9 players"),
    description: tr(
      "카드를 교환해 구매자의 보석을 맞추고, 마니또와의 점수 곱으로 승부한다.",
      "Swap hidden cards, match the buyers’ gems, and multiply scores with your manito.",
    ),
  },
  {
    session: "3일차 감옥 매치",
    category: "prison",
    rosterId: "piggy_bank",
    name: "돼지 저금통",
    players: tr("4명", "4 players"),
    description: tr(
      "오가는 저금통의 동전을 기억하고, 의심과 리셋 도전으로 승점을 얻는다.",
      "Remember the coins in circulating banks and score through doubts and reset challenges.",
    ),
  },
  {
    session: "4일차 메인 매치",
    category: "main",
    rosterId: "auction_bingo",
    name: "경매 빙고",
    players: tr("8명 (게스트 1명)", "8 players (1 guest)"),
    description: tr(
      "낙찰 결과가 숨겨진 경매에서 도형을 모아 빙고를 완성한다.",
      "Collect shapes through auctions with hidden outcomes to complete your bingo card.",
    ),
  },
  {
    session: "4일차 감옥 매치",
    category: "prison",
    rosterId: "wall_go",
    name: "벽바둑 2",
    players: tr("3명", "3 players"),
    description: tr(
      "서로 다른 말을 움직이고 벽을 세워 가장 넓은 영역을 확보한다.",
      "Move two kinds of counters and build walls to claim the largest territory.",
    ),
  },
  {
    session: "5일차 메인 매치",
    category: "main",
    rosterId: "hidden_word",
    name: "히든 워드",
    players: tr("6명", "6 players"),
    description: tr(
      "Word2Vec 유사도와 공개된 힌트로 상대의 숨겨진 단어를 추리한다.",
      "Use Word2Vec similarity scores and revealed clues to deduce each hidden word.",
    ),
  },
  {
    session: "5일차 감옥 매치",
    category: "prison",
    rosterId: "equation_tower",
    name: "수식의 탑",
    players: tr("3명", "3 players"),
    description: tr(
      "이동 횟수를 입찰하고 블록을 옮겨 목표 높이와 수식을 완성한다.",
      "Bid a move count, then rearrange blocks to reach the target height and value.",
    ),
  },
  {
    session: "6일차 메인 매치",
    category: "main",
    rosterId: "hit_stay",
    name: "HIT, STAY",
    players: tr("5명", "5 players"),
    description: tr(
      "한계 수를 넘지 않게 카드를 받고 베팅해 결승 직행을 노린다.",
      "Draw and bet without exceeding the limit to secure a place in the final.",
    ),
  },
  {
    session: "6일차 감옥 매치",
    category: "prison",
    rosterId: "gradation",
    name: "그라데이션",
    players: tr("3명", "3 players"),
    description: tr(
      "숫자와 위치를 숨긴 통을 내고 상대의 색과 공개 숫자로 승부한다.",
      "Submit concealed cups and deduce opponents’ numbers from their colors and revealed plays.",
    ),
  },
  {
    session: "7일차 결승 1경기",
    category: "final",
    rosterId: "card_janggi",
    name: "카드 장기",
    players: tr("2명", "2 players"),
    description: tr(
      "공개된 행마 카드로 말을 움직여 2라운드를 먼저 이긴다.",
      "Move with the current movement card and win two rounds to take the first final game.",
    ),
  },
  {
    session: "7일차 결승 2경기",
    category: "final",
    rosterId: "color_link",
    name: "컬러 링크",
    players: tr("2명", "2 players"),
    description: tr(
      "색 조각을 놓고 불가능 선언과 연결 증명으로 3라운드를 먼저 이긴다.",
      "Place colored pieces, challenge solvability and prove paths to win three rounds.",
    ),
  },
  {
    session: "7일차 결승 3경기",
    category: "final",
    rosterId: "equation",
    name: "수식 신호등",
    players: tr("2명", "2 players"),
    description: tr(
      "내 추측의 색 신호로 상대의 비밀 수식을 먼저 맞혀 우승을 가린다.",
      "Use private color feedback to deduce the opponent’s secret equation and decide the champion.",
    ),
  },
  {
    session: "유배지 매치 1",
    category: "exile",
    rosterId: "exile1",
    name: "피스 퍼즐",
    players: tr("4명", "4 players"),
    description: tr(
      "홈의 방향과 깊이를 살펴 8개의 피스로 격자를 완성한다.",
      "Match notch directions and depths to assemble eight pieces into a lattice.",
    ),
  },
  {
    session: "유배지 매치 2",
    category: "exile",
    rosterId: "exile2",
    name: "달라진 그림 찾기",
    players: tr("4명", "4 players"),
    description: tr(
      "원본을 기억하고 달라진 다섯 곳을 찾아 두 명의 생존자를 가린다.",
      "Remember the original and find five changes to secure one of two survival places.",
    ),
  },
  {
    session: "유배지 매치 3",
    category: "exile",
    rosterId: "exile3",
    name: "비밀 코드",
    players: tr("4명", "4 players"),
    description: tr(
      "26장 카드의 단서로 네 글자 코드를 추리하고 버저로 생존을 확정한다.",
      "Deduce a four-letter code from 26 cards and their clues, then buzz to secure survival.",
    ),
  },
  {
    session: "유배지 매치 4",
    category: "exile",
    rosterId: "exile4",
    name: "울타리 치기",
    players: tr("4명", "4 players"),
    description: tr(
      "같은 숫자 퍼즐에 하나의 고리를 그려 먼저 완성한 두 명이 생존한다.",
      "Draw one closed loop on the shared number puzzle; the first two finishers survive.",
    ),
  },
  {
    session: "유배지 매치 5",
    category: "exile",
    rosterId: "exile5",
    name: "대칭 퍼즐",
    players: tr("4명", "4 players"),
    description: tr(
      "파랑·빨강·초록 조각으로 세 대칭 도형을 완성한 두 명이 생존한다.",
      "The first two players to complete the blue, red and green symmetric shapes survive.",
    ),
  },
  {
    session: "유배지 매치 6",
    category: "exile",
    rosterId: "exile6",
    name: "만국기",
    players: tr("4명", "4 players"),
    description: tr(
      "네 명이 국기를 기억하고 본 국기 다섯 개를 골라 세 명이 생존한다.",
      "Four players identify five previously shown flags; the top three survive.",
    ),
  },
  {
    session: "유배지 매치 7",
    category: "exile",
    rosterId: "exile7",
    name: "네모 세기",
    players: tr("4명", "4 players"),
    description: tr(
      "숫자의 합이 목표인 직사각형을 세고 버저로 생존을 확정한다.",
      "Count rectangles whose cells sum to the target and buzz to secure survival.",
    ),
  },
  {
    session: "유배지 매치 8",
    category: "exile",
    rosterId: "exile8",
    name: "포인트 오목",
    players: tr("2명", "2 players"),
    description: tr(
      "세 교점에 비공개 입찰해 오목을 완성하고 본선 복귀권을 얻는다.",
      "Bid secretly for three intersections and make five in a row to return to the main match.",
    ),
  },
].sort((a, b) => gameOrder.indexOf(a.session) - gameOrder.indexOf(b.session));

const MATCH_FILTERS = [
  { id: "all", label: tr("전체", "All") },
  { id: "main", label: tr("메인 매치", "Main Match") },
  { id: "prison", label: tr("감옥 매치", "Prison Match") },
  { id: "exile", label: tr("유배지 매치", "Exile Match") },
  { id: "final", label: tr("결승전", "Finals") },
];

export function runHref(id = "", caseId) {
  const params = new URLSearchParams({ run: id });
  if (caseId) params.set("case", caseId);
  return href(`/?${params}`);
}

function runFolderName(id = "") {
  const parts = String(id).split("/").filter(Boolean);
  if (parts.length >= 2 && parts[0] === "matches") return parts[1];
  return parts[0] || id;
}

function formatStartedAt(ts) {
  if (!ts) return "";
  const d = new Date(ts);
  if (Number.isNaN(d.getTime())) return "";
  const mm = String(d.getMonth() + 1).padStart(2, "0");
  const dd = String(d.getDate()).padStart(2, "0");
  const hh = String(d.getHours()).padStart(2, "0");
  const mi = String(d.getMinutes()).padStart(2, "0");
  return `${mm}/${dd} ${hh}:${mi}`;
}

// Season 3 Piece, based on the close-up at 0:18 in the Netflix Korea trailer.
const piecePixels = [
  "................",
  "....hh..........",
  "...htthh........",
  "..httttthh......",
  "..hggttttthh....",
  "..gflggttttthh..",
  "..glflfggtttss..",
  "..glflflfggsss..",
  ".gflflflffgsss..",
  ".gflffllflgsss..",
  ".gfflfflflgss...",
  ".glfllfflfgss...",
  ".gglfffflfgss...",
  "...ggllfflgs....",
  ".....ggllfg.....",
  ".......gggg.....",
];
const pieceColors = {
  h: "#f4d29b",
  g: "#bf945c",
  t: "#56504a",
  f: "#181d23",
  s: "#80603f",
  l: "#8b7e68",
};

function PieceMark() {
  const canvas = useRef(null);
  useLayoutEffect(() => {
    const context = canvas.current.getContext("2d");
    piecePixels.forEach((row, y) => {
      [...row].forEach((pixel, x) => {
        if (pixel === ".") return;
        context.fillStyle = pieceColors[pixel];
        context.fillRect(x, y, 1, 1);
      });
    });
  }, []);
  return (
    <canvas
      className="brand-mark"
      ref={canvas}
      width={16}
      height={16}
      aria-hidden="true"
    />
  );
}

function BrandLink() {
  return (
    <a href={href("/")} className="brand">
      <PieceMark />
      <span>{siteTitle}</span>
    </a>
  );
}

export function Mast({ currentPage, replayPosition, children }) {
  const { pathname, search } = window.location;
  const [hash, setHash] = useState(() => window.location.hash);
  useEffect(() => {
    const updateHash = () => setHash(window.location.hash);
    window.addEventListener("hashchange", updateHash);
    return () => window.removeEventListener("hashchange", updateHash);
  }, []);
  const params = new URLSearchParams(search);
  if (replayPosition) {
    params.set("run", replayPosition.id);
    if (replayPosition.frame) params.set("at", replayPosition.frame);
    else params.delete("at");
    if (replayPosition.view !== "operator")
      params.set("view", replayPosition.view);
    else params.delete("view");
    if (replayPosition.selected) params.set("player", replayPosition.selected);
    else params.delete("player");
  }
  const page = pathname + (params.size ? `?${params}` : "") + hash;
  return (
    <header className="mast">
      <div
        className={
          children ? "shell mast-inner mast-with-picker" : "shell mast-inner"
        }
      >
        <BrandLink />
        {children && <div className="mast-picker">{children}</div>}
        <div className="mast-links">
          <a href="/roster" style={{ fontWeight: 700, color: "#f4d29b" }}>
            {tr("플레이어 선택", "Players")}
          </a>
          <InfoNav currentPage={currentPage} />
          <nav
            className="language-switch"
            aria-label={tr("언어 선택", "Language")}
          >
            <a
              href={href(page, "ko")}
              hrefLang="ko"
              lang="ko"
              aria-label="한국어"
              aria-current={language === "ko" ? "true" : undefined}
            >
              KO
            </a>
            <span aria-hidden="true">/</span>
            <a
              href={href(page, "en")}
              hrefLang="en"
              lang="en"
              aria-label="English"
              aria-current={language === "en" ? "true" : undefined}
            >
              EN
            </a>
          </nav>
          <a
            className="github-link"
            href="https://github.com/yhg8423/AI-in-Devils-Plan"
            target="_blank"
            rel="noopener"
            aria-label={tr("GitHub 저장소", "GitHub repository")}
          >
            <svg
              viewBox="0 0 16 16"
              width="16"
              height="16"
              aria-hidden="true"
              fill="currentColor"
            >
              <path d="M6.766 11.328c-2.063-.25-3.516-1.734-3.516-3.656 0-.781.281-1.625.75-2.188-.203-.515-.172-1.609.063-2.062.625-.078 1.468.25 1.968.703.594-.187 1.219-.281 1.985-.281.765 0 1.39.094 1.953.265.484-.437 1.344-.765 1.969-.687.218.422.25 1.515.046 2.047.5.593.766 1.39.766 2.203 0 1.922-1.453 3.375-3.547 3.64.531.344.89 1.094.89 1.954v1.625c0 .468.391.734.86.547C13.781 14.359 16 11.53 16 8.03 16 3.61 12.406 0 7.984 0 3.563 0 3.61 0 8.031a7.88 7.88 0 0 0 5.172 7.422c.422.156.828-.125.828-.547v-1.25c-.219.094-.5.156-.75.156-1.031 0-1.64-.562-2.078-1.609-.172-.422-.36-.672-.719-.719-.187-.015-.25-.093-.25-.187 0-.188.313-.328.625-.328.453 0 .844.281 1.25.86.313.452.64.655 1.031.655s.641-.14 1-.5c.266-.265.47-.5.657-.656" />
            </svg>
            <span>GitHub</span>
          </a>
        </div>
      </div>
    </header>
  );
}

export function SiteFooter({ currentPage }) {
  return (
    <footer className="site-footer">
      <div className="shell site-footer-inner">
        <div>
          <BrandLink />
          <p>
            {tr(
              "데블스 플랜 시즌 3의 게임을 AI의 시뮬레이션으로 재현한 비공식 팬 프로젝트입니다. 광고, 후원, 유료 결제 없이 무료로 운영합니다.",
              "An unofficial fan project that recreates the games from Season 3 of The Devil’s Plan with AI. Free to use, with no ads, donations, or paid features.",
            )}
          </p>
          <p>
            Made by <a href="https://www.hyeonggeun.com/">Hyeonggeun Yun</a>
          </p>
        </div>
        <InfoNav
          currentPage={currentPage}
          className="footer-nav"
          label={tr("하단 메뉴", "Footer navigation")}
        />
      </div>
    </footer>
  );
}

function PreviewArena() {
  const map = useRef(null);
  useLayoutEffect(() => drawSet(map.current), []);
  return (
    <figure className="home-set stage-window pixel-frame">
      <div
        className="home-set-art"
        role="img"
        aria-label={tr(
          "참가자들이 모인 픽셀 아트 메인홀",
          "Pixel art of the main hall with players",
        )}
      >
        <canvas
          ref={map}
          className="set-map"
          width={setWidth * 2}
          height={setHeight * 2}
          aria-hidden="true"
        />
        {Array.from({ length: 16 }, (_, index) => {
          const player = "P" + String(index + 1).padStart(2, "0");
          const [x, y] = setPoint(0, index);
          return (
            <span
              key={player}
              style={{
                left: (x / setWidth) * 100 + "%",
                top: (y / setHeight) * 100 + "%",
              }}
            >
              <Sprite player={player} />
            </span>
          );
        })}
      </div>
      <figcaption>
        <span>{tr("메인홀", "Main Hall")}</span>
      </figcaption>
    </figure>
  );
}

export function CasePicker({ game, onClose }) {
  const open = game !== null;
  const [cases, setCases] = useState(null);
  const [failed, setFailed] = useState(false);
  const dialog = useRef(null);
  useLayoutEffect(() => {
    if (open && !dialog.current.open) dialog.current.showModal();
    if (!open && dialog.current.open) dialog.current.close();
  }, [open]);
  useEffect(() => {
    if (!open) return;
    const controller = new AbortController();
    const { signal } = controller;
    setFailed(false);
    fetchCases(signal).then(setCases, () => {
      if (!signal.aborted) setFailed(true);
    });
    return () => controller.abort();
  }, [open]);

  const matchedGame = game
    ? games.find((g) => `${g.session} · ${g.name}` === game)
    : null;
  const available = cases
    ?.filter((record) => !record.superseded)
    .flatMap((record) => {
      const match = game
        ? [...record.matches, ...(record.exile_matches ?? [])].find(
            (item) => gameTitle(item.game) === gameTitle(game),
          )
        : record.matches[0];
      return match ? [{ record, match }] : [];
    });

  return (
    <dialog
      ref={dialog}
      className="case-dialog"
      id="case-picker"
      aria-labelledby="case-picker-title"
      aria-describedby={game ? "case-picker-game" : undefined}
      onClose={onClose}
    >
      <div className="case-dialog-heading">
        <div>
          <h2 id="case-picker-title">
            {tr("플레이 기록 선택", "Choose a replay")}
          </h2>
          {game && (
            <p id="case-picker-game" className="muted">
              {gameTitle(game)}
            </p>
          )}
        </div>
        <div style={{ display: "flex", alignItems: "center", gap: "10px" }}>
          {matchedGame && (
            <a
              href={`/roster?game=${matchedGame.rosterId}`}
              style={{
                padding: "7px 12px",
                borderRadius: "6px",
                background: "rgba(244, 210, 155, 0.14)",
                border: "1px solid #f4d29b",
                color: "#f4d29b",
                fontSize: "12px",
                fontWeight: 700,
                textDecoration: "none",
                whiteSpace: "nowrap",
              }}
            >
              {tr(
                `이 게임 플레이어 선택 (${matchedGame.players}) ★`,
                `Pick players (${matchedGame.players}) ★`,
              )}
            </a>
          )}
          <form method="dialog">
            <button
              className="case-dialog-close"
              aria-label={tr("닫기", "Close")}
            >
              ✕
            </button>
          </form>
        </div>
      </div>
      {!failed && !cases ? (
        <LoadingStatus />
      ) : !available?.length ? (
        <p role="status" className="muted">
          {failed
            ? tr(
                "플레이 기록을 불러오지 못했어요. 다시 열어 주세요.",
                "Couldn’t load the replays. Close and try again.",
              )
            : game
              ? tr(
                  "이 매치의 기록이 아직 없어요.",
                  "No replays are available for this match yet.",
                )
              : tr(
                  "아직 볼 수 있는 플레이 기록이 없어요.",
                  "No replays are available yet.",
                )}
        </p>
      ) : (
        <ol className="home-grid home-case-grid">
          {available.map(({ record, match }) => {
            const folder = runFolderName(record.id);
            const started = formatStartedAt(record.started_at);
            const displayTitle =
              match.custom_title || (started ? `${started} 매치` : folder);
            const names = match.player_names || [];
            const playerText =
              names.length <= 6
                ? names.join(" · ")
                : `${names.slice(0, 5).join(" · ")} 외 ${names.length - 5}명`;
            const isDone = match.status === "complete";
            const isStopped = match.status === "interrupted";
            const statusLabel = isDone
              ? tr("완료", "Done")
              : isStopped
                ? tr("중단됨", "Stopped")
                : tr("진행 중", "Live");
            const statusStyle = isDone
              ? {
                  color: "#34d399",
                  background: "rgba(52, 211, 153, 0.14)",
                  border: "1px solid rgba(52, 211, 153, 0.35)",
                }
              : isStopped
                ? {
                    color: "#f87171",
                    background: "rgba(248, 113, 113, 0.14)",
                    border: "1px solid rgba(248, 113, 113, 0.35)",
                  }
                : {
                    color: "#f4d29b",
                    background: "rgba(244, 210, 155, 0.14)",
                    border: "1px solid rgba(244, 210, 155, 0.4)",
                  };
            return (
              <li key={record.id}>
                <a className="home-card" href={runHref(match.id, record.id)}>
                  <div
                    style={{
                      display: "flex",
                      justifyContent: "space-between",
                      alignItems: "center",
                      gap: "8px",
                      width: "100%",
                    }}
                  >
                    <h3
                      style={{
                        margin: 0,
                        fontSize: "15px",
                        lineHeight: 1.3,
                        whiteSpace: "nowrap",
                        overflow: "hidden",
                        textOverflow: "ellipsis",
                        minWidth: 0,
                      }}
                    >
                      {displayTitle}
                    </h3>
                    <span
                      style={{
                        ...statusStyle,
                        fontSize: "11px",
                        fontWeight: 700,
                        padding: "2px 8px",
                        borderRadius: "999px",
                        whiteSpace: "nowrap",
                        flexShrink: 0,
                      }}
                    >
                      {statusLabel}
                    </span>
                  </div>
                  <p
                    className="muted"
                    style={{
                      fontSize: "11px",
                      margin: "2px 0 8px",
                      opacity: 0.72,
                      wordBreak: "break-all",
                    }}
                  >
                    📁 {folder}
                  </p>
                  {playerText && (
                    <p
                      style={{
                        margin: "0 0 10px",
                        fontSize: "13px",
                        lineHeight: 1.45,
                        color: "#eef1f7",
                        display: "-webkit-box",
                        WebkitLineClamp: 2,
                        WebkitBoxOrient: "vertical",
                        overflow: "hidden",
                      }}
                    >
                      👥 {playerText}
                    </p>
                  )}
                  {match.model_counts?.length > 0 && (
                    <div className="case-card-models">
                      <p>{tr("모델 정보", "Model information")}</p>
                      <ul>
                        {match.model_counts.map(
                          ({ provider, model, effort, count, guest }) => (
                            <li
                              key={`${provider}-${model}-${effort}-${Boolean(guest)}`}
                            >
                              {guest && tr("게스트 G01: ", "Guest G01: ")}
                              {provider && `${provider} · `}
                              {model ?? tr("스크립트", "Scripted")}
                              {effort && ` ${effort}`}
                              {count !== null &&
                                tr(
                                  ` (${count}명)`,
                                  ` (${count} ${count === 1 ? "player" : "players"})`,
                                )}
                            </li>
                          ),
                        )}
                      </ul>
                    </div>
                  )}
                  <span className="home-card-state">
                    {tr("플레이 확인하기", "Watch the replay")}{" "}
                    <span aria-hidden="true">→</span>
                  </span>
                </a>
              </li>
            );
          })}
        </ol>
      )}
    </dialog>
  );
}

export function Home({ onChooseCase }) {
  const [matchFilter, setMatchFilter] = useState("all");

  return (
    <>
      <Mast />
      <main className="shell home">
        <section className="home-hero" aria-labelledby="home-title">
          <div className="home-intro">
            <h1
              id="home-title"
              style={{
                fontSize: "clamp(24px, 2.85vw, 40px)",
                lineHeight: 1.25,
              }}
            >
              {tr(
                <>
                  타 서바이벌 플레이어가
                  <br />
                  데블스 플랜 3에
                  <br />
                  <span>참가한다면?</span>
                </>,
                "What if other survival show players joined The Devil’s Plan 3?",
              )}
            </h1>
            <p>
              {tr(
                "《더 지니어스》, 《소사이어티 게임》, 《피의 게임》, 《데블스 플랜》 등 역대 두뇌 서바이벌 64인 후보군에서 직접 선택한 AI 플레이어들이 데블스 플랜 3에 초대되었습니다. 각자의 성향과 전략을 지닌 플레이어들이 누구와 연합하고, 언제 배신하며, 누가 최후의 우승자가 될지 시뮬레이션으로 지켜보세요.",
                "AI players drafted from a 64-contestant pool across Korean brain survival shows have been invited to The Devil’s Plan Season 3. Watch who forms alliances, who betrays whom, and who claims the final victory across every match.",
              )}
            </p>
            <div className="home-actions">
              <button
                type="button"
                id="watch-from-day-one"
                className="home-primary"
                aria-haspopup="dialog"
                aria-controls="case-picker"
                onClick={() => onChooseCase()}
              >
                {tr("1일차부터 보기", "Watch from Day 1")}{" "}
                <span aria-hidden="true">▶</span>
              </button>
              <a href="/roster">
                {tr("플레이어 선택", "Pick Players")}{" "}
                <span aria-hidden="true">★</span>
              </a>
              <a href="#game-overview">
                {tr("게임 목록", "Games")} <span aria-hidden="true">↓</span>
              </a>
            </div>
          </div>
          <PreviewArena />
        </section>
        <section
          id="game-overview"
          className="home-matches"
          aria-labelledby="games-title"
        >
          <div
            className="home-section-head"
            style={{
              display: "flex",
              flexWrap: "wrap",
              justifyContent: "space-between",
              alignItems: "center",
              gap: "12px",
              marginBottom: "18px",
            }}
          >
            <h2 id="games-title" style={{ margin: 0 }}>
              {tr("게임 목록", "Games")}
            </h2>
            <div
              role="group"
              aria-label={tr("매치 종류 필터", "Match type filter")}
              style={{ display: "flex", flexWrap: "wrap", gap: "8px" }}
            >
              {MATCH_FILTERS.map(({ id, label }) => {
                const selected = matchFilter === id;
                const count =
                  id === "all"
                    ? games.length
                    : games.filter((g) => g.category === id).length;
                return (
                  <button
                    key={id}
                    type="button"
                    aria-pressed={selected}
                    onClick={() =>
                      setMatchFilter(selected && id !== "all" ? "all" : id)
                    }
                    style={{
                      padding: "6px 12px",
                      fontSize: "13px",
                      fontWeight: selected ? 700 : 500,
                      borderRadius: "4px",
                      cursor: "pointer",
                      border: selected
                        ? "1px solid #f4d29b"
                        : "1px solid rgba(255, 255, 255, 0.16)",
                      background: selected
                        ? "#f4d29b"
                        : "rgba(255, 255, 255, 0.04)",
                      color: selected ? "#181d23" : "#d7dde6",
                      transition: "all 0.15s ease",
                    }}
                  >
                    {label}{" "}
                    <span
                      style={{
                        opacity: selected ? 0.8 : 0.55,
                        marginLeft: "2px",
                      }}
                    >
                      {count}
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
          <ol className="home-grid">
            {games.map(({ session, category, name, players, description }) => {
              const isActive =
                matchFilter === "all" || category === matchFilter;
              const isHighlighted = matchFilter !== "all" && isActive;
              return (
                <li key={session}>
                  <button
                    className="home-card home-game-card"
                    type="button"
                    disabled={!isActive}
                    aria-disabled={!isActive}
                    aria-haspopup="dialog"
                    aria-controls="case-picker"
                    onClick={() =>
                      isActive && onChooseCase(`${session} · ${name}`)
                    }
                    style={
                      !isActive
                        ? {
                            opacity: 0.22,
                            filter: "grayscale(85%)",
                            cursor: "not-allowed",
                            pointerEvents: "none",
                          }
                        : isHighlighted
                          ? {
                              borderColor: "rgba(244, 210, 155, 0.6)",
                              boxShadow: "0 0 0 1px rgba(244, 210, 155, 0.25)",
                            }
                          : undefined
                    }
                  >
                    <div
                      style={{
                        display: "flex",
                        justifyContent: "space-between",
                        alignItems: "center",
                        gap: "8px",
                        width: "100%",
                      }}
                    >
                      <small>{gameTitle(session)}</small>
                      <span
                        style={{
                          fontSize: "11px",
                          fontWeight: 700,
                          color: "#f4d29b",
                          background: "rgba(244, 210, 155, 0.12)",
                          border: "1px solid rgba(244, 210, 155, 0.3)",
                          borderRadius: "999px",
                          padding: "2px 8px",
                          whiteSpace: "nowrap",
                        }}
                      >
                        {players}
                      </span>
                    </div>
                    <strong>{gameTitle(name)}</strong>
                    <span className="home-game-description">{description}</span>
                    <span className="home-card-state">
                      {tr("플레이 기록 선택", "Choose a replay")}{" "}
                      <span aria-hidden="true">→</span>
                    </span>
                  </button>
                </li>
              );
            })}
          </ol>
        </section>
      </main>
    </>
  );
}
