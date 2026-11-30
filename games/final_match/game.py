"""Each final game has its own log; only public series results carry forward."""

from games import match as runtime
from . import card_janggi, color_link, equation


GAMES = (("card_janggi", "카드 장기", card_janggi.play),
         ("color_link", "컬러 링크", color_link.play),
         ("equation_traffic_light", "수식 신호등", equation.play))
TITLES = (runtime.FINAL_ONE, runtime.FINAL_TWO, runtime.FINAL_THREE)


def validate_previous(previous, players, number):
    if previous is None:
        return
    if not isinstance(previous, dict):
        raise ValueError("이전 결승 경기 결과가 올바르지 않습니다.")
    scores, games = previous.get("scores"), previous.get("games")
    if (previous.get("finalists") != players or not isinstance(scores, dict) or set(scores) != set(players)
            or any(type(score) is not int or not 0 <= score <= 2 for score in scores.values())
            or not isinstance(games, list) or len(games) != number - 1):
        raise ValueError("이전 결승 경기의 참가자·승수·경기 기록이 올바르지 않습니다.")
    counted = dict.fromkeys(players, 0)
    for index, result in enumerate(games, 1):
        if (not isinstance(result, dict) or type(result.get("game")) is not int or result.get("game") != index
                or result.get("kind") != GAMES[index - 1][0] or result.get("winner") not in players):
            raise ValueError("이전 결승 경기가 순서대로 완료되어야 합니다.")
        counted[result["winner"]] += 1
    if counted != scores:
        raise ValueError("이전 결승 승수가 경기별 승자와 일치하지 않습니다.")
    if max(scores.values()) >= 2 or previous.get("series_complete"):
        raise ValueError("이미 두 경기를 이긴 우승자가 있어 결승전이 종료되었습니다.")


def play_stage(match, number=1):
    players = list(match.players)
    if type(number) is not int or number not in (1, 2, 3) or len(players) != 2 or len(set(players)) != 2:
        raise ValueError("결승 경기 번호는1~3, 참가자는 서로 다른 두 명이어야 합니다.")
    previous = match.previous_result
    validate_previous(previous, players, number)
    scores = previous["scores"].copy() if previous is not None else dict.fromkeys(players, 0)
    results = list(previous["games"]) if previous is not None else []
    match.relationship_reviews_enabled = False
    kind, name, engine = GAMES[number - 1]
    start = len(match.events)
    prior_filter = match.model_observations
    match.model_observations = lambda player, events: [event for event in events if event.turn >= start]
    try:
        match.event("final_setup", {"version": 2, "players": players, "game": number,
                    "games": [kind for kind, _, _ in GAMES], "wins_to_champion": 2,
                    "pieces_benefit": False, "scores": scores.copy()})
        match.event("final_game", {"game": number, "kind": kind, "name": name,
                    "scores": scores.copy(), "players": players})
        outcome = engine(match, game=number)
    finally:
        match.model_observations = prior_filter
    winner = outcome["winner"]
    if winner not in players:
        raise ValueError("결승 경기 승자가 참가자 명단에 없습니다.")
    scores[winner] += 1
    result = {"game": number, "kind": kind, **outcome, "scores": scores.copy(),
              "round_scores": outcome.get("scores", {})}
    results.append(result)
    match.event("final_game_result", result)
    complete = scores[winner] == 2
    other = next(player for player in players if player != winner)
    finish = {"runner_up": other} if complete else {}
    if complete:
        match.event("final_finish", {"winner": winner, **finish, "scores": scores.copy(), "games": results})
    return {"winner": winner, "ranking": [winner, other], "ranking_groups": [[winner], [other]],
            "scores": scores, "finalists": players, "survivors": [winner] if complete else players,
            "eliminated": [other] if complete else [], "pieces": match.pieces.copy(),
            "games": results, "series_complete": complete, **finish}


def run_stage_cli(number, argv=None):
    options = ({"previous_main": runtime.DAY_SIX_MAIN, "after_prison": True} if number == 1 else
               {"previous_match": TITLES[number - 2]})
    return runtime.run_cli(lambda match: play_stage(match, number), title=TITLES[number - 1],
                           seats=2, argv=argv, **options)
