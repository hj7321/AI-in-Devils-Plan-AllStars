"""Exact nine-cell Equation Traffic Light, with private simultaneous guesses."""

from base64 import b64decode, b64encode
from collections import Counter
from fractions import Fraction
from hashlib import sha256
from io import BytesIO
import json
import unicodedata

import pygame

from games.match import Decision, Match, encode


WIDTH = 9
SYMBOLS = tuple("0123456789+-*/=^")
SECONDS = 300
MAX_BITS = 4096
MAX_EXPONENT = 4096
_HUGE = object()  # A positive integer too large to materialize; 0^n and 1^n stay cheap.
_FALLBACK_SECRETS = (
    "12+3+4=19", "15-6+2=11", "3*4+15=27", "48/6+2=10",
    "2^3+12=20", "2^3^2=512", "10*10=100", "144/12=12",
    "12*12=144", "1/2+1/2=1", "1=2/2=3/3", "1=1^99999",
)
RULES = """수식 신호등 · 아홉 칸 수식 추리

두 참가자는 각자 5분 안에 정확히 아홉 글자의 참인 등식을 비공개로 만듭니다.
숫자 0~9와 + - * / = ^를 반복해서 쓸 수 있습니다. 등호가 적어도 하나 필요하며,
등호로 이어진 모든 값이 같아야 합니다. 숫자의 불필요한 맨 앞 0, 연속된 기호,
단항 부호, 괄호, 암묵적 곱셈과 0으로 나누기는 허용하지 않습니다.
거듭제곱을 먼저 오른쪽부터 계산하고, 곱셈·나눗셈, 덧셈·뺄셈 순으로 계산합니다.
분수는 반올림하지 않고 정확히 비교합니다. ×·÷와 전각 문자는 같은 ASCII 기호로 읽습니다.

매 턴 두 사람은 동시에 5분 안에 상대 수식을 추측합니다. 추측도 같은 문자로 아홉 칸을
채워야 하지만 참인 식일 필요는 없습니다. 계산 불가·연속 기호·등호 없는 추측도 가능합니다.
두 제출이 끝난 뒤 초록은 같은 자리, 노랑은 다른 자리에 남아 있는 같은 문자,
빨강은 남은 일치 문자가 없음을 뜻합니다. 중복 문자는 초록을 먼저 소진한 뒤
왼쪽 추측부터 노랑을 배정합니다. 제한 시간을 넘긴 추측에는 색 힌트를 주지 않습니다.
혼자 아홉 칸을 맞히면 승리합니다. 같은 턴 둘 다 맞히면 새 비밀 수식으로 재경기합니다.

구현 정책: 방송에서 확인되지 않은 0^0은 어느 위치에서도 거부합니다. 큰 거듭제곱은
0의 양수 거듭제곱과 1의 거듭제곱을 수를 만들지 않고 처리합니다. 그 밖에는 지수가
4096을 넘거나 중간 분수의 분자·분모가 4096비트를 넘는 식을 자원 한계로 거부합니다.
설정의 잘못된 응답·시간 초과에는 사전에 검증한 비공개 대체 수식을 씁니다.
힌트의 공개 범위는 방송 자료만으로 확정되지 않아, 진행 중 추측과 색은 본인에게만
보이고 대결이 끝날 때 양쪽 비밀 수식과 결과를 공개합니다. 상대의 비밀은 요청에 넣지 않습니다.
호출 예산 뒤 시연 행동은 본인에게 보인 초록 칸을 유지하고 남은 칸을 문자별로 탐색합니다.
정답 목록이나 수식 풀이를 모델에게 제공하지 않습니다. 대화·관계 평가·피스 사용은 없습니다.
"""


def normalize(text):
    if not isinstance(text, str):
        raise ValueError("아홉 문자 문자열이 필요합니다.")
    return unicodedata.normalize("NFKC", text.strip()).translate(str.maketrans({"×": "*", "÷": "/", "−": "-"}))


def parse_guess(text):
    value = normalize(text)
    if len(value) != WIDTH or any(char not in SYMBOLS for char in value):
        raise ValueError("숫자와 + - * / = ^로 아홉 칸을 채우세요.")
    return value


def _bounded(value):
    if max(value.numerator.bit_length(), value.denominator.bit_length()) > MAX_BITS:
        raise ValueError("수식의 중간값이 4096비트 한계를 넘습니다.")
    return value


class _Expression:
    def __init__(self, text):
        self.text, self.position = text, 0

    def take(self, symbols):
        if self.position < len(self.text) and self.text[self.position] in symbols:
            char = self.text[self.position]
            self.position += 1
            return char
        return None

    def number(self):
        start = self.position
        while self.position < len(self.text) and self.text[self.position] in "0123456789":
            self.position += 1
        digits = self.text[start:self.position]
        if not digits or len(digits) > 1 and digits[0] == "0":
            raise ValueError("부호 없는 정수가 필요하며 선행 0은 금지합니다.")
        return int(digits)

    def power(self):
        base = self.number()
        if self.take("^") is None:
            return base
        exponent = self.power()
        if base == 0 and exponent == 0:
            raise ValueError("0^0은 정의하지 않습니다.")
        if exponent == 0 or base == 1:
            return 1
        if base == 0:
            return 0
        if (exponent is _HUGE or exponent > MAX_EXPONENT
                or (base.bit_length() - 1) * exponent >= MAX_BITS):
            return _HUGE
        value = base ** exponent
        return _HUGE if value.bit_length() > MAX_BITS else value

    def factor(self):
        value = self.power()
        if value is _HUGE:
            raise ValueError("큰 거듭제곱이 수식의 자원 한계를 넘습니다.")
        return Fraction(value)

    def product(self):
        value = self.factor()
        while operation := self.take("*/"):
            other = self.factor()
            if operation == "/" and not other:
                raise ValueError("0으로 나눌 수 없습니다.")
            value = _bounded(value * other if operation == "*" else value / other)
        return value

    def sum(self):
        value = self.product()
        while operation := self.take("+-"):
            other = self.product()
            value = _bounded(value + other if operation == "+" else value - other)
        return value


def expression_value(text):
    """Evaluate the small grammar directly; no Python evaluation or floats."""
    if not isinstance(text, str) or not text or len(text) > WIDTH:
        raise ValueError("수식 길이가 올바르지 않습니다.")
    expression = _Expression(text)
    value = expression.sum()
    if expression.position != len(text):
        raise ValueError("수식에 허용되지 않는 문자나 연산 순서가 있습니다.")
    return value


def parse_equation(text):
    equation = parse_guess(text)
    sides = equation.split("=")
    if len(sides) < 2:
        raise ValueError("등호가 필요합니다.")
    values = [expression_value(side) for side in sides]
    if any(value != values[0] for value in values[1:]):
        raise ValueError("등호로 이어진 모든 값이 같아야 합니다.")
    return equation


def _action(text, field):
    value = text
    if isinstance(text, str) and text.lstrip().startswith("{"):
        data = json.loads(text)
        if not isinstance(data, dict) or set(data) != {field}:
            raise ValueError(f"{field} 문자열 하나를 제출하세요.")
        value = data[field]
    return parse_equation(value) if field == "equation" else parse_guess(value)


def _accepts(text, field):
    try:
        _action(text, field)
        return True
    except (ValueError, TypeError, RecursionError):
        return False


def feedback(secret, guess):
    """Consume exact positions before assigning remaining repeated symbols."""
    secret, guess = parse_guess(secret), parse_guess(guess)
    colors = ["green" if actual == proposed else "red" for actual, proposed in zip(secret, guess, strict=True)]
    remaining = Counter(char for char, color in zip(secret, colors, strict=True) if color != "green")
    for index, char in enumerate(guess):
        if colors[index] != "green" and remaining[char]:
            colors[index] = "yellow"
            remaining[char] -= 1
    return colors


def next_guess(history, order=SYMBOLS):
    """Finite character probes know only this player's non-timeout feedback."""
    known = [None] * WIDTH
    for row in history:
        if row["timeout"]:
            continue
        for index, color in enumerate(row["colors"]):
            if color == "green":
                known[index] = row["guess"][index]
    if all(known):
        return "".join(known)
    for symbol in order:
        probe = "".join(char or symbol for char in known)
        if not any(not row["timeout"] and all(char is not None or row["guess"][index] == symbol
                   for index, char in enumerate(known)) for row in history):
            return probe
    raise ValueError("일관된 힌트에서는 모든 문자를 탐색한 뒤 정답이 확정되어야 합니다.")


def board(player, secret=None, history=()):
    """Return a real PNG containing only the recipient's secret and own rows."""
    pygame.font.init()
    shown = list(history)[-16:]
    width, height = 980, 280 + 52 * len(shown)
    surface = pygame.Surface((width, height))
    surface.fill("#111a23")
    title, font, small = (pygame.font.Font(None, size) for size in (34, 30, 22))
    def text(value, x, y, style=font):
        surface.blit(style.render(str(value), True, "#f7f3e7"), (x, y))
    text("EQUATION TRAFFIC LIGHT / PRIVATE VIEW", 28, 22, title)
    text(f"Player: {player} | Your secret: {secret or 'not submitted'}", 28, 68)
    text("Opponent secret is hidden. ASCII operators: + - * / = ^", 28, 111, small)
    text("Your guesses / green = exact, yellow = elsewhere, red = absent", 28, 145, small)
    if len(history) > len(shown):
        text(f"Latest {len(shown)} of {len(history)} rows; earlier feedback remains in your record.", 28, 178, small)
    palette = {"green": "#217a57", "yellow": "#94731c", "red": "#913e48", "none": "#394552"}
    for index, row in enumerate(shown):
        y = 210 + index * 52
        text(row["turn"], 28, y + 10, small)
        for column, symbol in enumerate(row["guess"]):
            x = 90 + column * 66
            color = "none" if row["timeout"] else row["colors"][column]
            pygame.draw.rect(surface, palette[color], (x, y, 56, 44), border_radius=4)
            text(symbol, x + 18, y + 10)
        if row["timeout"]:
            text("TIMEOUT / NO HINT", 705, y + 13, small)
    output = BytesIO()
    pygame.image.save(surface, output, "equation-private.png")
    png = output.getvalue()
    return {"id": sha256(png).hexdigest()[:16], "width": width, "height": height,
            "image": "data:image/png;base64," + b64encode(png).decode("ascii")}


def _png(view):
    return (b64decode(view["image"].partition(",")[2]),)


def observations(name, events):
    """Only own current-duel records; completed opponent secrets stay out of play."""
    latest = next((index for index in range(len(events) - 1, -1, -1)
                   if events[index].msg_type == "signal_turn"
                   and json.loads(events[index].content)["turn"] == 1), 0)
    return [event for index, event in enumerate(events)
            if (event.visible_to == "all" or name in event.visible_to)
            and (event.msg_type == "rules" and "수식 신호등" in event.content
                 or event.msg_type == "signal_setup"
                 or index >= latest and (event.msg_type.startswith("signal_")
                    and event.msg_type != "signal_round_result"
                    or event.msg_type in {"action", "decision_note", "invalid_action"}
                    and json.loads(event.content).get("phase", "").startswith("signal_")))]


def play(match: Match, *, game=3):
    players = list(match.players)
    if len(players) != 2 or len(set(players)) != 2:
        raise ValueError("수식 신호등에는 서로 다른 두 참가자가 필요합니다.")
    previous_observations = match.model_observations
    match.model_observations = observations
    try:
        return _play(match, players, game)
    finally:
        match.model_observations = previous_observations


def _play(match, players, game):
    match.event("rules", RULES)
    match.event("signal_setup", {"game": game, "width": WIDTH, "symbols": list(SYMBOLS),
                                "players": players, "seconds": SECONDS, "feedback_visibility": "owner"})
    duel, total_turns = 0, 0
    while True:
        duel += 1
        context = {"game": game, "duel": duel}
        defaults = {name: match.policy.choice(_FALLBACK_SECRETS) for name in players}
        times = {}
        replies = match.decide_together("signal_secret", {name: Decision(
            "수식 신호등. 300초 안에 아홉 글자 참인 등식을 비공개 설정하세요. "
            '숫자와 + - * / = ^만 사용하고 {"equation":"아홉글자수식"}으로 제출하세요. '
            "선행0·연속기호·단항부호·0분모·0^0은 금지합니다. 상대 비밀은 보이지 않습니다.",
            encode({"equation": defaults[name]}), valid=lambda text: _accepts(text, "equation"))
            for name in players}, response_times=times,
            images_by_player={name: _png(board(name)) for name in players}, max_reviews=0)
        secrets = {name: defaults[name] if times.get(name, 0) > SECONDS * 1_000_000_000
                   else _action(replies[name], "equation") for name in players}
        history = {name: [] for name in players}
        orders = {name: match.policy.sample(list(SYMBOLS), len(SYMBOLS)) for name in players}
        for name in players:
            match.event("signal_secret", {**context, "player": name, "equation": secrets[name],
                "timeout": times.get(name, 0) > SECONDS * 1_000_000_000,
                "elapsed_ns": times.get(name, 0), "board": board(name, secrets[name])}, private=[name], actor=name)
            match.event("signal_ready", {**context, "player": name})
        turn = 0
        while True:
            turn += 1
            total_turns += 1
            current = {**context, "turn": turn}
            match.event("signal_turn", current)
            times = {}
            replies = match.decide_together("signal_guess", {name: Decision(
                f"수식 신호등 대결{duel}, 턴{turn}. 300초 안에 상대의 아홉 글자 수식을 추측하세요. "
                f"내가 설정한 비밀은 {secrets[name]}. 내 추측·힌트 기록 {encode(history[name])}. "
                '추측은 계산이 맞지 않아도 됩니다. {"guess":"아홉글자추측"}으로 제출하세요. '
                "두 제출 뒤 본인에게만 힌트가 주어집니다. 상대 비밀이나 이번 제출은 볼 수 없습니다.",
                encode({"guess": next_guess(history[name], orders[name])}),
                valid=lambda text: _accepts(text, "guess")) for name in players},
                response_times=times,
                images_by_player={name: _png(board(name, secrets[name], history[name])) for name in players},
                max_reviews=0)
            guesses = {name: _action(replies[name], "guess") for name in players}
            for name in players:
                match.event("signal_guess", {**current, "player": name, "guess": guesses[name]}, private=[name], actor=name)
            solved = []
            for name in players:
                other = next(player for player in players if player != name)
                timeout = times.get(name, 0) > SECONDS * 1_000_000_000
                colors = [] if timeout else feedback(secrets[other], guesses[name])
                row = {**current, "player": name, "guess": guesses[name], "colors": colors, "timeout": timeout}
                history[name].append(row)
                match.event("signal_feedback", {**row, "elapsed_ns": times.get(name, 0),
                    "board": board(name, secrets[name], history[name])}, private=[name], actor=name)
                if colors == ["green"] * WIDTH:
                    solved.append(name)
            if solved:
                winner = solved[0] if len(solved) == 1 else None
                match.event("signal_round_result", {**current, "winner": winner, "tied": winner is None,
                    "secrets": secrets.copy(), "scores": {name: int(name in solved) for name in players}})
                if winner is not None:
                    return {"winner": winner, "rounds": total_turns, "replays": duel - 1, "duels": duel}
                break


def main(argv=None):
    from .game import run_stage_cli
    return run_stage_cli(3, argv)


if __name__ == "__main__":
    main()
