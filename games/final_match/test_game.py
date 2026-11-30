"""Separate final-game runs, cumulative wins, inherited logs and resume."""

from contextlib import redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from games import match as runtime
from games.match import Match
from . import card_janggi, color_link, equation, game
from .__main__ import main as package_main


PLAYERS = ("A", "B")


def rows(match, kind):
    return [json.loads(event.content) for event in match.events if event.msg_type == kind]


def records(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def write_completed(path, header, result):
    path.write_text(json.dumps({"type": "match", **header}) + "\n"
                    + json.dumps({"type": "result", **result}) + "\n", encoding="utf-8")


class StageTests(unittest.TestCase):
    def controlled(self, number, winner, previous=None):
        match = Match(PLAYERS, 7, pieces=[3, 8])
        match.previous_result = previous
        old_filter = lambda player, events: events
        match.model_observations = old_filter
        match.event("old_secret", "past stage strategy", private=["A"])
        calls = []
        def engine(match, *, game):
            self.assertFalse(match.relationship_reviews_enabled)
            visible = match.model_observations("A", match.observations("A"))
            self.assertTrue(any(e.msg_type == "final_setup" for e in visible))
            self.assertFalse(any(e.msg_type == "old_secret" for e in visible))
            calls.append(game)
            match.event("current_secret", "current stage strategy", private=["A"])
            visible = match.model_observations("B", match.observations("B"))
            self.assertFalse(any(e.msg_type == "current_secret" for e in visible))
            return {"winner": winner, "scores": {winner: 2}, "rounds": 2}
        engines = [(kind, name, engine) for kind, name, _ in game.GAMES]
        with patch.object(game, "GAMES", engines):
            outcome = game.play_stage(match, number)
        self.assertIs(match.model_observations, old_filter)
        self.assertEqual(outcome["pieces"], {"A": 3, "B": 8})
        self.assertEqual(calls, [number])
        self.assertEqual(outcome["games"][-1]["round_scores"], {winner: 2})
        return match, outcome

    def test_first_game_winner_does_not_become_champion(self):
        match, outcome = self.controlled(1, "A")
        self.assertEqual(outcome["winner"], "A")
        self.assertEqual(outcome["scores"], {"A": 1, "B": 0})
        self.assertFalse(outcome["series_complete"])
        self.assertEqual(outcome["survivors"], list(PLAYERS))
        self.assertEqual(outcome["eliminated"], [])
        self.assertNotIn("runner_up", outcome)
        self.assertFalse(rows(match, "final_finish"))
        self.assertEqual(len(outcome["games"]), 1)

    def test_second_game_carries_completed_state_and_can_end_two_to_zero(self):
        _, first = self.controlled(1, "A")
        original = deepcopy(first)
        match, second = self.controlled(2, "A", first)
        self.assertEqual(first, original)
        self.assertEqual(rows(match, "final_setup")[0]["scores"], {"A": 1, "B": 0})
        self.assertEqual(second["scores"], {"A": 2, "B": 0})
        self.assertTrue(second["series_complete"])
        self.assertEqual(second["survivors"], ["A"])
        self.assertEqual(second["eliminated"], ["B"])
        self.assertEqual(second["runner_up"], "B")
        self.assertEqual(rows(match, "final_finish")[0]["winner"], "A")
        self.assertEqual([result["game"] for result in second["games"]], [1, 2])

    def test_split_previous_games_reach_only_the_deciding_stage(self):
        _, first = self.controlled(1, "B")
        match, second = self.controlled(2, "A", first)
        self.assertEqual(second["scores"], {"A": 1, "B": 1})
        self.assertFalse(second["series_complete"])
        self.assertFalse(rows(match, "final_finish"))
        match, third = self.controlled(3, "B", second)
        self.assertEqual(third["scores"], {"A": 1, "B": 2})
        self.assertTrue(third["series_complete"])
        self.assertEqual(third["ranking_groups"], [["B"], ["A"]])
        self.assertEqual([result["game"] for result in third["games"]], [1, 2, 3])
        self.assertEqual(len(rows(match, "final_game")), 1)
        self.assertEqual(rows(match, "final_game")[0]["game"], 3)

    def test_each_standalone_stage_starts_at_zero_and_never_invents_missing_wins(self):
        for number in (1, 2, 3):
            with self.subTest(number=number):
                match, outcome = self.controlled(number, "B")
                self.assertEqual(rows(match, "final_setup")[0]["scores"], {"A": 0, "B": 0})
                self.assertEqual(outcome["scores"], {"A": 0, "B": 1})
                self.assertFalse(outcome["series_complete"])
                self.assertEqual([result["game"] for result in outcome["games"]], [number])

    def test_invalid_previous_state_and_completed_series_are_rejected_before_engine(self):
        _, first = self.controlled(1, "A")
        _, completed = self.controlled(2, "A", first)
        wrong_score = {**first, "scores": {"A": 2, "B": 0}}
        wrong_order = deepcopy(first)
        wrong_order["games"][0]["game"] = 2
        wrong_winner = deepcopy(first)
        wrong_winner["games"][0]["winner"] = "outsider"
        wrong_players = {**first, "finalists": ["A", "C"]}
        boolean_score = {**first, "scores": {"A": True, "B": 0}}
        for previous, number in ((completed, 3), (first, 3), (wrong_score, 2), (wrong_order, 2),
                                 (wrong_winner, 2), (wrong_players, 2), (boolean_score, 2)):
            match = Match(PLAYERS, 1, pieces=[3, 8])
            match.previous_result = previous
            with self.subTest(previous=previous, number=number), patch.object(game, "GAMES", [
                    (kind, name, lambda *args, **kwargs: self.fail("engine must not run")) for kind, name, _ in game.GAMES]):
                with self.assertRaises(ValueError):
                    game.play_stage(match, number)

    def test_engine_error_restores_observation_filter(self):
        for failure in (RuntimeError("interrupted"), {"winner": "outsider"}):
            match = Match(PLAYERS, 1)
            prior = lambda player, events: events
            match.model_observations = prior
            def engine(*args, **kwargs):
                if isinstance(failure, Exception):
                    raise failure
                return failure
            with patch.object(game, "GAMES", [(kind, name, engine) for kind, name, _ in game.GAMES]):
                with self.assertRaises((ValueError, RuntimeError)):
                    game.play_stage(match, 1)
            self.assertIs(match.model_observations, prior)
        for players in (["A"], ["A", "A"], ["A", "B", "C"]):
            with self.assertRaises(ValueError):
                game.play_stage(Match(players, 1), 1)
        for number in (0, 4, True, 1.0):
            with self.assertRaises(ValueError):
                game.play_stage(Match(PLAYERS, 1), number)


class StageCliTests(unittest.TestCase):
    def setUp(self):
        self.directory = TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.root = Path(self.directory.name)
        self.stdout = redirect_stdout(StringIO())
        self.stderr = redirect_stderr(StringIO())
        self.stdout.__enter__()
        self.stderr.__enter__()
        self.addCleanup(self.stdout.__exit__, None, None, None)
        self.addCleanup(self.stderr.__exit__, None, None, None)
        self.paid = patch("games.match.open_model", side_effect=AssertionError("No paid models in CLI tests"))
        self.paid.start()
        self.addCleanup(self.paid.stop)

    def engine(self, winners, calls):
        def play(match, *, game):
            self.assertFalse(match.relationship_reviews_enabled)
            calls.append((game, match.players, match.pieces.copy(), match.previous_result))
            winner = winners[game - 1]
            return {"winner": winner, "scores": {winner: 2}, "rounds": 2}
        return [(kind, name, play) for kind, name, _ in game.GAMES]

    def day_six_sources(self):
        main_log, prison_log = self.root / "main.jsonl", self.root / "prison.jsonl"
        write_completed(main_log, {"game": runtime.DAY_SIX_MAIN, "players": list("ABCD"),
                        "pieces": dict.fromkeys("ABCD", 0), "seed": 1},
                        {"ranking": list("ABCD"), "prison": ["B", "C"], "eliminated": ["D"], "pieces": dict.fromkeys("ABCD", 0)})
        write_completed(prison_log, {"game": runtime.DAY_SIX_PRISON, "players": ["B", "C"],
                        "pieces": {"B": 0, "C": 0}, "seed": 1, "from_main": str(main_log)},
                        {"ranking": ["C", "B"], "eliminated": ["B"], "pieces": {"B": 0, "C": 0}})
        return main_log, prison_log

    def test_three_module_clis_write_separate_linked_logs_from_day_six(self):
        main_log, prison_log = self.day_six_sources()
        outputs = [self.root / f"final-{number}.jsonl" for number in (1, 2, 3)]
        calls = []
        with patch.object(game, "GAMES", self.engine(["A", "C", "A"], calls)):
            card_janggi.main(["--from-main", str(main_log), "--from-prison", str(prison_log),
                             "--model-turns", "0", "--output", str(outputs[0])])
            color_link.main(["--from-match", str(outputs[0]), "--model-turns", "0", "--output", str(outputs[1])])
            equation.main(["--from-match", str(outputs[1]), "--model-turns", "0", "--output", str(outputs[2])])
        titles = (runtime.FINAL_ONE, runtime.FINAL_TWO, runtime.FINAL_THREE)
        for number, (path, title) in enumerate(zip(outputs, titles), 1):
            log = records(path)
            self.assertEqual(log[0]["game"], title)
            self.assertEqual(log[0]["players"], ["A", "C"])
            self.assertEqual(log[-1]["series_complete"], number == 3)
            self.assertEqual(len(log[-1]["games"]), number)
            self.assertEqual(log[0]["final_scores"], {"A": int(number > 1), "C": int(number > 2)})
            if number > 1:
                self.assertEqual(log[0]["from_match"], str(outputs[number - 2]))
        self.assertEqual(records(outputs[0])[0]["from_main"], str(main_log))
        self.assertEqual(records(outputs[0])[0]["from_prison"], str(prison_log))
        self.assertEqual(records(outputs[2])[-1]["scores"], {"A": 2, "C": 1})
        self.assertEqual([number for number, *_ in calls], [1, 2, 3])
        self.assertTrue(all(players == ("A", "C") and pieces == {"A": 0, "C": 0} for _, players, pieces, _ in calls))

    def test_standalone_each_module_and_package_alias_execute_one_stage(self):
        calls = []
        entries = ((card_janggi.main, 1, runtime.FINAL_ONE), (color_link.main, 2, runtime.FINAL_TWO),
                   (equation.main, 3, runtime.FINAL_THREE), (package_main, 1, runtime.FINAL_ONE))
        with patch.object(game, "GAMES", self.engine(["A", "A", "A"], calls)):
            for index, (main, number, title) in enumerate(entries):
                path = self.root / f"standalone-{index}.jsonl"
                main(["--players", "A", "B", "--pieces", "3", "8", "--model-turns", "0", "--output", str(path)])
                log = records(path)
                self.assertEqual(log[0]["game"], title)
                self.assertEqual(log[-1]["scores"], {"A": 1, "B": 0})
                self.assertFalse(log[-1]["series_complete"])
                self.assertEqual(log[-1]["games"][0]["game"], number)
                self.assertIsNone(calls[-1][-1])
        self.assertEqual([number for number, *_ in calls], [1, 2, 3, 1])

    def test_third_cli_rejects_already_completed_series_before_output_and_engine(self):
        first, second, third = [self.root / f"stage-{number}.jsonl" for number in (1, 2, 3)]
        calls = []
        with patch.object(game, "GAMES", self.engine(["A", "A", "B"], calls)):
            card_janggi.main(["--players", "A", "B", "--model-turns", "0", "--output", str(first)])
            color_link.main(["--from-match", str(first), "--model-turns", "0", "--output", str(second)])
            with self.assertRaises(SystemExit):
                equation.main(["--from-match", str(second), "--model-turns", "0", "--output", str(third)])
        self.assertFalse(third.exists())
        self.assertEqual([number for number, *_ in calls], [1, 2])

    def test_previous_log_title_and_explicit_roster_conflicts_are_rejected(self):
        first = self.root / "first.jsonl"
        calls = []
        with patch.object(game, "GAMES", self.engine(["A", "B", "A"], calls)):
            card_janggi.main(["--players", "A", "B", "--model-turns", "0", "--output", str(first)])
            wrong_title = self.root / "wrong-title.jsonl"
            log = records(first)
            log[0]["game"] = runtime.FINAL_THREE
            wrong_title.write_text("\n".join(json.dumps(row) for row in log) + "\n", encoding="utf-8")
            for source, extra in ((wrong_title, []), (first, ["--players", "A", "B"])):
                target = self.root / "rejected.jsonl"
                with self.assertRaises(SystemExit):
                    color_link.main(["--from-match", str(source), *extra, "--model-turns", "0", "--output", str(target)])
                self.assertFalse(target.exists())
        self.assertEqual([number for number, *_ in calls], [1])

    def test_resume_restores_previous_match_path_score_and_single_stage_event_prefix(self):
        first, second = self.root / "first.jsonl", self.root / "second.jsonl"
        calls = []
        with patch.object(game, "GAMES", self.engine(["A", "B", "A"], calls)):
            card_janggi.main(["--players", "A", "B", "--pieces", "3", "8", "--model-turns", "0", "--output", str(first)])
        interrupted = True
        def engine(match, *, game):
            self.assertEqual(game, 2)
            self.assertEqual(match.previous_result["scores"], {"A": 1, "B": 0})
            match.event("stage_probe", {"game": game})
            if interrupted:
                raise RuntimeError("provider stopped")
            return {"winner": "B", "scores": {"B": 3}, "rounds": 3}
        with patch.object(game, "GAMES", [(kind, name, engine) for kind, name, _ in game.GAMES]):
            with self.assertRaisesRegex(RuntimeError, "provider stopped"):
                color_link.main(["--from-match", str(first), "--model-turns", "0", "--output", str(second)])
            before = second.read_text(encoding="utf-8").splitlines()
            self.assertEqual(json.loads(before[-1])["type"], "interrupted")
            interrupted = False
            color_link.main(["--resume", "--output", str(second)])
        after = second.read_text(encoding="utf-8").splitlines()
        self.assertEqual(after[:len(before) - 1], before[:-1])
        log = list(map(json.loads, after))
        self.assertEqual(log[0]["from_match"], str(first))
        self.assertEqual(log[0]["final_scores"], {"A": 1, "B": 0})
        self.assertEqual(log[-1]["scores"], {"A": 1, "B": 1})
        self.assertFalse(log[-1]["series_complete"])
        self.assertEqual(sum(row.get("msg_type") == "stage_probe" for row in log), 1)
        with self.assertRaises(SystemExit):
            color_link.main(["--resume", "--output", str(second)])


if __name__ == "__main__":
    unittest.main()
