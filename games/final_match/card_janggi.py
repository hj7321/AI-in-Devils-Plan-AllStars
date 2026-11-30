"""Card Janggi, with private movement queues and public board images.

Broadcast-rule transcript: https://www.transcripts.foreverdreaming.org/viewtopic.php?t=270457
Board reference: https://www.puzzlthink.com/ko/card-janggi/guide
Jumping, blocked-card passes and repetition replays are explicit simulator policies.
"""

from base64 import b64decode, b64encode
from collections import Counter
from hashlib import sha256
from io import BytesIO
import json

import pygame

from ..match import Decision, Match, encode


CARDS = ("rat", "horse", "monkey", "elephant", "giraffe")
WIDTH, HEIGHT = 5, 6
ORDER_SECONDS, MOVE_SECONDS = 180, 90
RULES = """카드 장기 · 결승 1경기
5×6 판에서 큰 말 1개와 작은 말 3개씩으로 겨룹니다. x는 왼쪽부터 1~5,
y는 위부터 1~6입니다. 상대 큰 말을 잡거나 내 큰 말이 상대 큰 말의 시작 칸에 들어가면 이깁니다.
먼저 두 라운드를 이기면 이 경기의 승자입니다. 첫 라운드 선공은 추첨하고 다음 라운드는 교대합니다.

모든 말은 이번 공개 행마 카드에 따라 움직입니다. rat는 상하좌우 1칸, horse는 한 방향 2칸과
직각 1칸의 나이트 이동, monkey는 주변 여덟 칸 중 1칸, elephant는 대각선 한 방향 1~2칸,
giraffe는 상하좌우 정확히 2칸입니다. 내 말이 있는 칸에는 갈 수 없고 상대 말 칸으로 가면 잡습니다.
elephant는 중간 말을 넘지 못합니다. 시뮬레이터에서는 horse와 giraffe가 중간 말을 뛰어넘습니다.

각자 180초 안에 다섯 카드의 사용 순서를 비공개로 정합니다. 후공의 첫 묶음만 다섯 종류 중 네 장을
골라 배치합니다. 첫 카드는 동시에 공개하고 선공부터 번갈아 움직입니다. 한 수는 90초이며 이동 직후
자신의 다음 카드를 공개합니다. 마지막 카드를 쓰면 상대의 다음 수 전에 180초 안에 다섯 장을 다시
배치하고 첫 카드를 공개합니다. 상대에게는 현재 카드만 보이며 뒤집힌 순서는 보이지 않습니다.
90초를 넘기면 상대가 그 카드로 내 말 하나를 대신 움직입니다. 대화나 관계 평가는 없습니다.

시뮬레이터 보완: 합법 수가 없으면 그 카드만 소모합니다. 말 위치·차례·양쪽 남은 카드 순서가
정확히 같은 상태가 세 번 나타나면 무승부로 새 판을 다시 둡니다. 재경기 때 선공을 교대하고
승점은 그대로 둡니다. 말 개수나 수 제한으로 승자를 정하지 않습니다. 배치 시간 초과·잘못된 응답·
모델 호출 상한 뒤에는 같은 규칙을 통과하는 시연 행동을 사용합니다. 대신 두기도 늦으면 시연 수를 둡니다.
"""


def initial_pieces(players):
    pieces = []
    for index, player in enumerate(players):
        y, front = (6, 5) if index == 0 else (1, 2)
        pieces.append({"id": f"{player}:K", "player": player, "kind": "king", "x": 3, "y": y})
        for number, (x, yy) in enumerate(((2, y), (3, front), (4, y)), 1):
            pieces.append({"id": f"{player}:P{number}", "player": player, "kind": "pawn", "x": x, "y": yy})
    return pieces


def parse_order(text, count=5):
    data = json.loads(text)
    if (not isinstance(data, dict) or set(data) != {"cards"} or not isinstance(data["cards"], list)
            or len(data["cards"]) != count or any(card not in CARDS for card in data["cards"])
            or len(set(data["cards"])) != count):
        raise ValueError(f"cards에 서로 다른 행마 카드 {count}장을 순서대로 지정하세요.")
    return data["cards"]


def legal_moves(pieces, player, card):
    if card not in CARDS:
        raise ValueError("알 수 없는 행마 카드입니다.")
    occupied = {(piece["x"], piece["y"]): piece for piece in pieces}
    moves = []
    for piece in pieces:
        if piece["player"] != player:
            continue
        for y in range(1, HEIGHT + 1):
            for x in range(1, WIDTH + 1):
                dx, dy = x - piece["x"], y - piece["y"]
                ax, ay = abs(dx), abs(dy)
                allowed = {"rat": ax + ay == 1, "horse": sorted((ax, ay)) == [1, 2],
                           "monkey": max(ax, ay) == 1,
                           "elephant": ax == ay and ax in (1, 2),
                           "giraffe": (ax == 2 and ay == 0) or (ax == 0 and ay == 2)}[card]
                if not allowed or occupied.get((x, y), {}).get("player") == player:
                    continue
                if card == "elephant" and ax == 2 and (piece["x"] + dx // 2, piece["y"] + dy // 2) in occupied:
                    continue
                moves.append({"piece": piece["id"], "to": [x, y]})
    return moves


def parse_move(text, pieces, player, card):
    data = json.loads(text)
    if (not isinstance(data, dict) or set(data) != {"piece", "to"} or not isinstance(data["piece"], str)
            or not isinstance(data["to"], list) or len(data["to"]) != 2
            or any(type(value) is not int for value in data["to"]) or data not in legal_moves(pieces, player, card)):
        raise ValueError("공개 카드로 움직일 내 말의 ID와 합법적인 도착 좌표를 지정하세요.")
    return data


def _accepts(parser, text, *args):
    try:
        parser(text, *args)
        return True
    except (ValueError, TypeError, RecursionError):
        return False


def move_piece(pieces, player, card, action, players):
    action = parse_move(encode(action), pieces, player, card)
    moving = next(piece for piece in pieces if piece["id"] == action["piece"])
    captured = next((piece for piece in pieces if [piece["x"], piece["y"]] == action["to"]), None)
    after = [{**piece, **(dict(zip(("x", "y"), action["to"])) if piece is moving else {})}
             for piece in pieces if piece is not captured]
    home = [3, 1 if player == players[0] else 6]
    reason = ("capture_king" if captured and captured["kind"] == "king" else
              "enter_home" if moving["kind"] == "king" and action["to"] == home else None)
    return after, player if reason else None, reason, captured["id"] if captured else None


def position_key(pieces, player, orders):
    return (tuple(sorted((p["id"], p["x"], p["y"]) for p in pieces)), player,
            tuple((name, tuple(cards)) for name, cards in orders.items()))


def board(pieces, players, visible_cards=None):
    """Render public positions and current cards, never the hidden queues."""
    pygame.font.init()
    canvas = pygame.Surface((520, 690))
    canvas.fill("#152331")
    font, small = pygame.font.Font(None, 25), pygame.font.Font(None, 20)

    def label(value, position, color="#f7ead0", face=font):
        rendered = face.render(str(value), True, color)
        canvas.blit(rendered, rendered.get_rect(center=position))

    label("CARD JANGGI", (260, 25))
    for index, name in enumerate(players):
        label(f"{name}: {(visible_cards or {}).get(name) or '-'}", (260, 53 + index * 23), face=small)
    for y in range(1, 7):
        label(y, (28, 90 + y * 80), face=small)
        for x in range(1, 6):
            rectangle = pygame.Rect(50 + (x - 1) * 85, 130 + (y - 1) * 80, 85, 80)
            pygame.draw.rect(canvas, "#c2a577" if (x + y) % 2 else "#d3bc92", rectangle)
            pygame.draw.rect(canvas, "#594b37", rectangle, 1)
            if x == 3 and y in (1, 6):
                pygame.draw.rect(canvas, "#9c6538", rectangle.inflate(-12, -12), 2)
    for x in range(1, 6):
        label(x, (92 + (x - 1) * 85, 112), face=small)
    for piece in pieces:
        center = (92 + (piece["x"] - 1) * 85, 170 + (piece["y"] - 1) * 80)
        first = piece["player"] == players[0]
        pygame.draw.circle(canvas, "#142c3c" if first else "#fff5db", center, 31)
        pygame.draw.circle(canvas, "#f5c261" if first else "#446e8d", center, 32, 3)
        label(piece["id"].split(":")[-1], center, "#fff5db" if first else "#142c3c")
    label(f"BOTTOM {players[0]} / TOP {players[1]}", (260, 642), face=small)
    stream = BytesIO()
    pygame.image.save(canvas, stream, "PNG")
    png = stream.getvalue()
    return {"id": sha256(png).hexdigest()[:16], "width": 520, "height": 690,
            "image": "data:image/png;base64," + b64encode(png).decode("ascii")}


def _scripted_move(pieces, player, card, players, policy, *, hostile=False):
    """Fallback judgments stay inside the simulator, outside model prompts."""
    choices = legal_moves(pieces, player, card)
    opponent = next(name for name in players if name != player)
    enemy_king = next(piece for piece in pieces if piece["player"] == opponent and piece["kind"] == "king")

    def score(action):
        after, winner, _, captured = move_piece(pieces, player, card, action, players)
        piece = next(piece for piece in after if piece["id"] == action["piece"])
        target_y = 1 if player == players[0] else 6
        distance = abs(piece["x"] - 3) + abs(piece["y"] - target_y)
        attack = abs(piece["x"] - enemy_king["x"]) + abs(piece["y"] - enemy_king["y"])
        return 10000 * bool(winner) + 80 * bool(captured) - (distance * 3 if piece["kind"] == "king" else attack)

    best = (min if hostile else max)(map(score, choices))
    return policy.choice([action for action in choices if score(action) == best])


def _png(pieces, players, orders):
    view = board(pieces, players, {name: cards[0] if cards else None for name, cards in orders.items()})
    return (b64decode(view["image"].partition(",")[2]),)


def _orders(match, names, counts, pieces, players, orders, context):
    defaults = {}
    for name in names:
        cards = list(CARDS)
        match.policy.shuffle(cards)
        defaults[name] = cards[:counts[name]]
    decisions = {name: Decision(
        f"카드 장기 {context['round']}라운드. 당신은 {name}. 첨부 공개 판을 보고 "
        f"{ORDER_SECONDS}초 안에 행마 카드 {counts[name]}장의 사용 순서를 비공개로 정하세요. "
        f"카드 ID: {', '.join(CARDS)}. 각 종류는 한 번만 쓸 수 있습니다. "
        'JSON {"cards":["카드ID",...]}만 제출하세요.',
        encode({"cards": defaults[name]}),
        valid=lambda text, name=name: _accepts(parse_order, text, counts[name])) for name in names}
    times = {}
    replies = match.decide_together("janggi_order", decisions, response_times=times,
                                    images=_png(pieces, players, orders), max_reviews=0)
    for name in names:
        late = times.get(name, 0) > ORDER_SECONDS * 1_000_000_000
        orders[name] = defaults[name] if late else parse_order(replies[name], counts[name])
        match.event("janggi_order", {**context, "player": name, "cards": orders[name].copy(),
                    "timeout": late}, private=[name], actor=name)
    for name in names:
        match.event("janggi_card", {**context, "player": name, "card": orders[name][0], "remaining": len(orders[name])})


def play(match: Match, *, game=1):
    players = list(match.players)
    if len(players) != 2 or len(set(players)) != 2:
        raise ValueError("카드 장기에는 서로 다른 참가자 두 명이 필요합니다.")
    match.event("rules", RULES)
    match.event("janggi_setup", {"game": game, "width": WIDTH, "height": HEIGHT,
                "players": players, "cards": list(CARDS), "homes": {players[0]: [3, 6], players[1]: [3, 1]}})
    first_index = match.rng.randrange(2)
    scores, results = dict.fromkeys(players, 0), []
    number, attempts = 1, 0
    while max(scores.values()) < 2:
        replay = 0
        while True:
            attempts += 1
            first = players[(first_index + attempts - 1) % 2]
            other = next(name for name in players if name != first)
            pieces, orders = initial_pieces(players), {name: [] for name in players}
            context = {"game": game, "round": number, "replay": replay}
            match.event("janggi_round", {**context, "first": first, "pieces": pieces, "scores": scores.copy()})
            _orders(match, players, {first: 5, other: 4}, pieces, players, orders, context)
            player, turn, seen = first, 0, Counter()
            winner, reason = None, None
            while reason is None:
                key = position_key(pieces, player, orders)
                seen[key] += 1
                if seen[key] == 3:
                    reason = "threefold_repetition"
                    break
                turn += 1
                card = orders[player][0]
                choices = legal_moves(pieces, player, card)
                if not choices:
                    match.event("janggi_pass", {**context, "turn": turn, "player": player, "card": card})
                else:
                    controller, timeout = player, False
                    view = _png(pieces, players, orders)
                    for delegated in (False, True):
                        default = _scripted_move(pieces, player, card, players, match.policy, hostile=delegated)
                        prompt = (f"카드 장기 {number}라운드 {turn}번째 수. 당신은 {controller}. "
                            + (f"{player}가 시간을 넘겼으므로 그 참가자의 말을 대신 움직이세요. " if delegated else "")
                            + f"움직일 말의 소유자: {player}. 현재 행마 카드: {card}. "
                            f"공개 말 위치: {encode(pieces)}. 공개 카드: "
                            + encode({name: cards[0] for name, cards in orders.items()})
                            + '. 첨부 판에서 90초 안에 JSON {"piece":"말ID","to":[x,y]}만 제출하세요. '
                            + "상대의 뒤집힌 카드 순서는 알 수 없습니다.")
                        times = {}
                        replies = match.decide_together("janggi_penalty" if delegated else "janggi_move",
                            {controller: Decision(prompt, encode(default), valid=lambda text: _accepts(parse_move, text, pieces, player, card))},
                            response_times=times, images=view, max_reviews=0)
                        late = times.get(controller, 0) > MOVE_SECONDS * 1_000_000_000
                        action = default if late else parse_move(replies[controller], pieces, player, card)
                        if not late or delegated:
                            break
                        timeout = True
                        controller = next(name for name in players if name != player)
                    moving = next(piece for piece in pieces if piece["id"] == action["piece"])
                    origin = [moving["x"], moving["y"]]
                    pieces, winner, reason, captured = move_piece(pieces, player, card, action, players)
                    match.event("janggi_move", {**context, "turn": turn, "player": player, "controller": controller,
                                "piece": action["piece"], "from": origin, "to": action["to"], "captured": captured,
                                "pieces": pieces, "card": card, "timeout": timeout})
                if reason:
                    break
                orders[player].pop(0)
                if orders[player]:
                    match.event("janggi_order", {**context, "player": player, "cards": orders[player].copy()}, private=[player], actor=player)
                    match.event("janggi_card", {**context, "player": player, "card": orders[player][0], "remaining": len(orders[player])})
                else:
                    _orders(match, [player], {player: 5}, pieces, players, orders, context)
                player = next(name for name in players if name != player)
            if winner:
                scores[winner] += 1
            result = {**context, "winner": winner, "reason": reason, "scores": scores.copy(), "pieces": pieces, "turns": turn}
            results.append(result)
            match.event("janggi_round_result", result)
            if winner:
                break
            replay += 1
        number += 1
    winner = max(players, key=scores.get)
    return {"winner": winner, "scores": scores, "rounds": number - 1, "attempts": attempts,
            "replays": attempts - number + 1, "results": results}


def main(argv=None):
    from .game import run_stage_cli
    return run_stage_cli(1, argv)


if __name__ == "__main__":
    main()
