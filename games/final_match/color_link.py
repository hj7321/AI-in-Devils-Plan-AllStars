"""Public placements, challenges, and mechanically checked constructive proofs.

Five masks follow JH's viewer reconstruction, not independently verified TV diagrams.
No solvability oracle is used to validate placements or included in model prompts.
"""

from collections import Counter
from io import BytesIO
import json

import pygame

from ..match import Decision, encode


COLORS = tuple("ABCDEFGHIJKLMN")
PALETTE = ("#ef6570", "#57baf0", "#f7ca57", "#80cb75", "#ba87ed", "#f39653", "#6dd3c6",
           "#ed8cc3", "#d8dd78", "#8299ef", "#cfa17b", "#79bfa1", "#f0aba5", "#adadce")
MIN_PATH, PLACE_SECONDS, PROOF_SECONDS = 6, 180, 300
BOARD_PACK = "viewer-log-v1"
BOARD_SOURCE = "https://www.youtube.com/watch?v=emmI304L0R8"
BOARD_PROVENANCE = "JH viewer reconstruction; board diagrams are not independently verified against Netflix footage."
# A dot is playable; # is blocked. Each round keeps its own enclosing grid.
MASKS = (
    ("viewer_round_1", (".........",) * 9),
    ("viewer_round_2", (
        "...........", ".#########.", ".#.......#.", ".#.##.##.#.", ".#.#...#.#.",
        ".#.#.#.#.#.", ".#.#...#.#.", ".#.#####.#.", ".#.......#.", ".####.####.", "...........")),
    ("viewer_round_3", (
        "####.......", "#####......", "######.....", "#####......", "####.......", "###.....#..",
        "##.....###.", "#.....#####", ".....######", "....#######", "...########")),
    ("viewer_round_4", ("..........",) * 11),
    ("viewer_round_5", (
        ".........", ".........", ".........", ".........", ".........", ".###.###.",
        ".........", ".........", ".........", ".........", ".........")),
)
FIXED = (
    {"X": ((2, 2), (3, 7)), "Y": ((7, 2), (2, 4))},
    {},
    {"X": ((11, 1), (1, 11))},
    {},
    {"X": ((3, 2), (8, 10)), "Y": ((7, 3), (2, 9))},
)
RULES = """컬러 링크 · 결승 2경기
라운드마다 크기와 모양이 다른 판에서 두 참가자가 번갈아 말을 놓습니다. 바깥이 잘리거나 내부에 막힌 칸이
있으며, 첨부 그림에서 열린 칸에만 놓고 연결할 수 있습니다. x는 왼쪽부터, y는 위부터 각각1로 시작합니다.
각 판의 가로·세로 범위와 막힌 칸은 라운드 시작에 공개합니다.
14가지 색 A~N의 말이 각각2개입니다. 미리 놓인 X·Y 쌍도 연결해야 합니다.
첫 차례 선공만1개를 놓고, 이후180초 안에 서로 다른 색2개를 놓습니다. 이미 놓인 말은 못 옮깁니다.

같은 색의 두 말을 상하좌우로 이어 모든 색의 길이 서로 겹치거나 교차하지 않아야 합니다.
모든 길은 양 끝 말을 포함해6칸 이상이며, 자기 길도 같은 칸을 두 번 지나지 않습니다.
하나만 놓인 색은 아직 안 놓인 짝의 자리도 빈칸에 정해 같은 조건으로 연결합니다.
판 전체를 채울 필요는 없습니다. 배치 시 정답 가능성을 프로그램이 미리 보증하지 않습니다.

상대가 놓은 뒤 불가능하다고 판단하면 배치 대신 challenge를 선언할 수 있습니다.
직전 배치자가300초 안에 모든 색의 연결 경로를 한꺼번에 제출해 증명합니다.
증명 성공은 증명자1점, 실패·시간 초과는 선언자1점입니다. 배치180초 초과는 즉시 라운드 패배입니다.
먼저3점을 얻으면 이 경기의 승자입니다. 첫 선공은 추첨하며 다음부터 패자가 선후공을 정합니다.
승리 가능성과 선언 실패 위험을 함께 판단하세요. 대화·관계 평가는 없습니다.

판 자료: JH의 「데블스플랜3 [결승전] 로그」 영상 도해를 옮긴 viewer-log-v1 묶음입니다.
1~5라운드 가로×세로는9×9,11×11,11×11,10×11,9×11이며, 막힌 칸과 미리 놓인X·Y도 도해를 따릅니다.
이는 시청자 재구성 자료이며 넷플릭스 방송 원본의 모든 칸과 독립적으로 대조한 도면은 아닙니다.
자료: https://www.youtube.com/watch?v=emmI304L0R8
재현 정책:
연결은 직교 인접 칸만 허용합니다. 마지막 말이1개면1개를 놓고, 놓을 말/빈칸이 부족하면 선언만 가능합니다.
선후공 선택 시간 초과는 선공으로 처리합니다. 형식 오류·모델 호출 상한 뒤에는 시연 행동을 사용하며,
증명의 틀린 경로는 수정하지 않고 실패로 판정합니다. 시연의 경로 탐색은 참가 모델에게 제공되지 않습니다.
"""


def layout(number):
    index = (number - 1) % len(MASKS)
    name, rows = MASKS[index]
    cells = [[x, y] for y, row in enumerate(rows, 1) for x, value in enumerate(row, 1) if value == "."]
    fixed = [{"color": color, "x": x, "y": y} for color, points in FIXED[index].items() for x, y in points]
    return {"name": name, "width": len(rows[0]), "height": len(rows), "cells": cells, "fixed": fixed}


def remaining(pieces):
    used = Counter(piece["color"] for piece in pieces)
    return {color: 2 - used[color] for color in COLORS}


def placement_count(cells, pieces, first=False):
    counts = remaining(pieces)
    free = len(cells) - len(pieces)
    total = sum(counts.values())
    count = min(1 if first or total == 1 else 2, total)
    return count if free >= count and sum(value > 0 for value in counts.values()) >= count else 0


def parse_action(text, cells, pieces, required, can_challenge):
    value = json.loads(text)
    if (can_challenge and isinstance(value, dict) and set(value) == {"challenge"}
            and value["challenge"] is True):
        return value
    if (not isinstance(value, dict) or set(value) != {"place"} or not required
            or not isinstance(value["place"], list) or len(value["place"]) != required):
        raise ValueError("필요한 수의 place 배열 또는 challenge를 지정하세요.")
    available = remaining(pieces)
    free = {tuple(cell) for cell in cells} - {(piece["x"], piece["y"]) for piece in pieces}
    colors = set()
    for piece in value["place"]:
        if (not isinstance(piece, dict) or set(piece) != {"color", "x", "y"}
                or not isinstance(piece["color"], str) or available.get(piece["color"], 0) < 1
                or piece["color"] in colors or type(piece["x"]) is not int or type(piece["y"]) is not int
                or (piece["x"], piece["y"]) not in free):
            raise ValueError("서로 다른 사용 가능한 색을 빈 열린 칸에 놓으세요.")
        colors.add(piece["color"])
        free.remove((piece["x"], piece["y"]))
    return value


def parse_proof(text):
    value = json.loads(text)
    if not isinstance(value, dict) or set(value) != {"paths"} or not isinstance(value["paths"], dict):
        raise ValueError("paths 객체에 색별 좌표 배열을 제출하세요.")
    return value["paths"]


def accepts(parser, text, *args):
    try:
        parser(text, *args)
        return True
    except (ValueError, TypeError, RecursionError):
        return False


def check_proof(cells, pieces, paths):
    """Validate the submitted witness; never infer that an unproved board is impossible."""
    groups = {}
    for piece in pieces:
        groups.setdefault(piece["color"], []).append((piece["x"], piece["y"]))
    if not isinstance(paths, dict) or set(paths) != set(groups):
        return False, "missing_colors"
    allowed, used = {tuple(cell) for cell in cells}, set()
    for color, endpoints in groups.items():
        path = paths[color]
        if (not isinstance(path, list) or not MIN_PATH <= len(path) <= len(cells)
                or any(not isinstance(cell, list) or len(cell) != 2
                       or any(type(n) is not int for n in cell) for cell in path)):
            return False, "invalid_path"
        coordinates = list(map(tuple, path))
        route = set(coordinates)
        if len(route) != len(path) or not route <= allowed or route & used:
            return False, "blocked_or_overlap"
        if any(abs(a[0] - b[0]) + abs(a[1] - b[1]) != 1 for a, b in zip(coordinates, coordinates[1:])):
            return False, "not_adjacent"
        ends = {coordinates[0], coordinates[-1]}
        if (len(endpoints) == 2 and ends != set(endpoints)) or (len(endpoints) == 1 and endpoints[0] not in ends):
            return False, "wrong_endpoints"
        others = {(piece["x"], piece["y"]) for piece in pieces if piece["color"] != color}
        if route & others:
            return False, "occupied_endpoint"
        used.update(route)
    return True, "connected"


def scripted_proof(cells, pieces):
    """A bounded, public-state fallback. Failure to find a witness concedes the proof."""
    allowed = {tuple(cell) for cell in cells}
    endpoints = {}
    for piece in pieces:
        endpoints.setdefault(piece["color"], []).append((piece["x"], piece["y"]))
    occupied = {(piece["x"], piece["y"]) for piece in pieces}
    used, paths = set(), {}
    for color, ends in endpoints.items():
        start, target = ends[0], ends[-1] if len(ends) == 2 else None
        forbidden = used | (occupied - set(ends))
        budget = 6000

        def visit(path):
            nonlocal budget
            budget -= 1
            if budget < 0:
                return None
            current = path[-1]
            if len(path) >= MIN_PATH and (target is None or current == target):
                return path
            if current == target and len(path) > 1:
                return None
            neighbors = [(current[0] + dx, current[1] + dy) for dx, dy in ((1, 0), (0, 1), (-1, 0), (0, -1))]
            if target:
                neighbors.sort(key=lambda p: abs(p[0] - target[0]) + abs(p[1] - target[1]))
            for cell in neighbors:
                if cell in allowed and cell not in forbidden and cell not in path:
                    result = visit([*path, cell])
                    if result:
                        return result
            return None

        path = visit([start])
        if path is None:
            return {}
        paths[color] = [list(cell) for cell in path]
        used.update(path)
    return paths


def board_image(cells, pieces, paths=None, *, width=None, height=None):
    pygame.font.init()
    width = max((cell[0] for cell in cells), default=1) if width is None else width
    height = max((cell[1] for cell in cells), default=1) if height is None else height
    if type(width) is not int or type(height) is not int or min(width, height) < 1:
        raise ValueError("판의 가로·세로는 양의 정수여야 합니다.")
    left, top = 74, 75
    step = min(72, (1100 - left - 24) // width, (1100 - top - 70) // height)
    if step < 20:
        raise ValueError("판이 이미지에 읽을 수 있는 크기로 들어가지 않습니다.")
    image_width, image_height = max(620, left + width * step + 24), top + height * step + 70
    image = pygame.Surface((image_width, image_height))
    image.fill("#15212c")
    font, small = pygame.font.Font(None, min(28, step // 2)), pygame.font.Font(None, 23)
    def label(value, center, ink="#f6edd9", style=font):
        text = style.render(str(value), True, ink)
        image.blit(text, text.get_rect(center=center))
    def point(x, y):
        return round(left + (x - .5) * step), round(top + (y - .5) * step)
    label(f"COLOR LINK / {width} x {height}", (image_width // 2, 24))
    for x in range(1, width + 1):
        label(x, (point(x, 1)[0], 59))
    for y in range(1, height + 1):
        label(y, (37, point(1, y)[1]))
    allowed = {tuple(cell) for cell in cells}
    for y in range(1, height + 1):
        for x in range(1, width + 1):
            rect = pygame.Rect(left + (x - 1) * step, top + (y - 1) * step, step - 2, step - 2)
            pygame.draw.rect(image, "#c5b28f" if (x, y) in allowed else "#080e14", rect)
            if (x, y) not in allowed:
                pygame.draw.line(image, "#35424f", rect.topleft, rect.bottomright, 2)
    palette = {**dict(zip(COLORS, PALETTE)), "X": "#1e2631", "Y": "#fcfcf4"}
    for color, path in (paths or {}).items():
        if len(path) >= 2:
            pygame.draw.lines(image, palette[color], False, [point(x, y) for x, y in path], max(3, step // 8))
    for piece in pieces:
        color = piece["color"]
        center = point(piece["x"], piece["y"])
        radius = min(24, step // 3)
        pygame.draw.circle(image, palette[color], center, radius)
        pygame.draw.circle(image, "#eee4cc", center, radius + 1, 2)
        label(color, center, "#ffffff" if color == "X" else "#15212c")
    label("All paths >= 6 cells / no overlapping paths", (image_width // 2, top + height * step + 22), style=small)
    label("Blocked cells cannot be placed on or crossed", (image_width // 2, top + height * step + 49), style=small)
    stream = BytesIO()
    pygame.image.save(image, stream, "PNG")
    return stream.getvalue()


def _default_action(match, cells, pieces, required, challenge):
    if challenge and (not required or len({p["color"] for p in pieces}) * MIN_PATH > len(cells)
                      or (len(pieces) >= 9 and match.policy.random() < .35)):
        return {"challenge": True}
    free = [cell for cell in cells if not any([p["x"], p["y"]] == cell for p in pieces)]
    colors = match.policy.sample([color for color, count in remaining(pieces).items() if count], required)
    return {"place": [{"color": color, "x": cell[0], "y": cell[1]}
                      for color, cell in zip(colors, match.policy.sample(free, required))]}


def play(match, *, game=2):
    players = list(match.players)
    if len(players) != 2 or len(set(players)) != 2:
        raise ValueError("컬러 링크에는 서로 다른 참가자 두 명이 필요합니다.")
    match.event("rules", RULES)
    match.event("link_setup", {"game": game, "colors": [*COLORS, "X", "Y"],
                "min_path": MIN_PATH, "players": players, "goal": 3, "board_pack": BOARD_PACK,
                "board_source": BOARD_SOURCE, "board_provenance": BOARD_PROVENANCE,
                "boards": [{"round": number, "name": name, "width": len(rows[0]), "height": len(rows)}
                           for number, (name, rows) in enumerate(MASKS, 1)]})
    scores, results = dict.fromkeys(players, 0), []
    first = match.rng.choice(players)
    loser = None
    for number in range(1, 6):
        view = layout(number)
        cells, pieces = view["cells"], [piece.copy() for piece in view["fixed"]]
        dimensions = {key: view[key] for key in ("width", "height")}
        if loser is not None:
            times = {}
            replies = match.decide_together("link_first", {loser: Decision(
                f"다음 컬러 링크 판을 확인하고{PLACE_SECONDS}초 안에 선공 first 또는 후공 second를 고르세요.",
                "first", options=("first", "second"))}, images=(board_image(cells, pieces, **dimensions),),
                response_times=times, max_reviews=0)
            first = loser if replies[loser] == "first" or times.get(loser, 0) > PLACE_SECONDS * 1_000_000_000 else next(p for p in players if p != loser)
        context = {"game": game, "round": number, **dimensions}
        match.event("link_round", {**context, **view, "first": first, "scores": scores.copy(), "pieces": pieces.copy()})
        player, previous, turn = first, None, 0
        while True:
            turn += 1
            required = placement_count(cells, pieces, first=turn == 1)
            match.event("link_turn", {**context, "turn": turn, "player": player,
                        "required": required, "remaining": remaining(pieces)})
            default = _default_action(match, cells, pieces, required, previous is not None)
            prompt = (f"컬러 링크 {number}라운드 {turn}턴. 판 가로{view['width']}칸·세로{view['height']}칸. "
                f"당신은{player}. 열린 칸:{encode(cells)}. "
                f"현재 말:{encode(pieces)}. 남은 말:{encode(remaining(pieces))}. "
                f"{PLACE_SECONDS}초 안에 서로 다른 색 {required}개를 배치하세요. "
                'JSON {"place":[{"color":"색ID","x":정수,"y":정수},...]}.'
                + (' 상대의 직전 배치가 불가능하면 대신 {"challenge":true}로 선언할 수 있습니다.' if previous else " 첫 차례에는 선언할 수 없습니다.")
                + (" 배치할 수 없으므로 선언해야 합니다." if not required else ""))
            times = {}
            replies = match.decide_together("link_place", {player: Decision(prompt, encode(default),
                valid=lambda text: accepts(parse_action, text, cells, pieces, required, previous is not None))},
                images=(board_image(cells, pieces, **dimensions),), response_times=times, max_reviews=0)
            if times.get(player, 0) > PLACE_SECONDS * 1_000_000_000:
                winner, reason = next(p for p in players if p != player), "placement_timeout"
                break
            action = parse_action(replies[player], cells, pieces, required, previous is not None)
            if "challenge" in action:
                match.event("link_challenge", {**context, "turn": turn, "challenger": player, "defender": previous})
                fallback = scripted_proof(cells, pieces)
                proof_times = {}
                replies = match.decide_together("link_prove", {previous: Decision(
                    f"{player}가 불가능을 선언했습니다. 당신은{previous}. 첨부 판의 모든 색에 대해 "
                    f"{PROOF_SECONDS}초 안에 겹치지 않는6칸 이상 경로를 직접 증명하세요. "
                    f"열린 칸:{encode(cells)}. 말:{encode(pieces)}. "
                    'JSON {"paths":{"색ID":[[x,y],...]}}. 한 말만 있는 색은 다른 끝을 빈칸에 정하세요.',
                    encode({"paths": fallback}), valid=lambda text: accepts(parse_proof, text))},
                    images=(board_image(cells, pieces, **dimensions),), response_times=proof_times, max_reviews=0)
                paths = parse_proof(replies[previous])
                valid, reason = check_proof(cells, pieces, paths)
                timeout = proof_times.get(previous, 0) > PROOF_SECONDS * 1_000_000_000
                if timeout:
                    valid, reason = False, "proof_timeout"
                match.event("link_proof", {**context, "player": previous, "paths": paths, "valid": valid,
                            "reason": reason, "pieces": pieces.copy(), "timeout": timeout})
                winner = previous if valid else player
                break
            pieces.extend(action["place"])
            match.event("link_placement", {**context, "turn": turn, "player": player,
                        "placed": action["place"], "pieces": pieces.copy(), "remaining": remaining(pieces)})
            previous, player = player, next(p for p in players if p != player)
        scores[winner] += 1
        loser = next(p for p in players if p != winner)
        result = {**context, "winner": winner, "reason": reason, "scores": scores.copy(), "turns": turn}
        results.append(result)
        match.event("link_round_result", result)
        if scores[winner] == 3:
            return {"winner": winner, "scores": scores, "rounds": number, "results": results}


def main(argv=None):
    from .game import run_stage_cli
    return run_stage_cli(2, argv)


if __name__ == "__main__":
    main()
