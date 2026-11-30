"""Exact parsing, private feedback, deadlines, finite deduction and replay."""

from base64 import b64decode
from contextlib import redirect_stderr, redirect_stdout
from fractions import Fraction
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from games.match import Match, encode, run_cli
from games.models import StrategyNote
from . import equation as game


PLAYERS = ["A", "B"]
SECRETS = {"A": "1=1^99999", "B": "12*12=144"}


def rows(match, kind):
    return [json.loads(event.content) for event in match.events if event.msg_type == kind]


def live():
    return Match(PLAYERS, 17, models=dict.fromkeys(PLAYERS, object()), live_turns=100)


def silent(match):
    match.relationship_reviews_enabled = False
    return game.play(match)


class ParserTests(unittest.TestCase):
    def test_precedence_exact_fractions_and_true_chained_equalities(self):
        self.assertEqual(game.expression_value("2^3^2"), 512)
        self.assertEqual(game.expression_value("3+8/2*3"), 15)
        self.assertEqual(game.expression_value("1/3+1/6"), Fraction(1, 2))
        self.assertEqual(game.expression_value("4-9"), -5)
        for equation in (*game._FALLBACK_SECRETS, "1=1=1=1=1", "0=0^99999", "1=1^9^9^9", "0=0^9^999"):
            with self.subTest(equation=equation):
                self.assertEqual(game.parse_equation(equation), equation)
        self.assertEqual(game.parse_equation("１２×１２＝１４４"), "12*12=144")
        self.assertEqual(game.parse_equation("１４４÷１２＝１２"), "144/12=12")

    def test_rejects_false_unsafe_or_ambiguous_equations(self):
        for equation in ("12+3+4=20", "01+2+3=06", "1++2=3+00", "-1+2=1+00", "1/0+0=0+0",
                         "0^0+1=1+0", "1=1^0^0^0", "2^9^9=000", "1=2=1=1=1", "123456789",
                         "(1+2)*3=9", "1.5*2=3+0", "1 2*12=144", "x=1+2+3+4", "1==1==1=1"):
            with self.subTest(equation=equation), self.assertRaises(ValueError):
                game.parse_equation(equation)
        for expression in ("2^9^9", "9^999999", "2^^3", "3(2)", "", "01", "1/-2"):
            with self.subTest(expression=expression), self.assertRaises(ValueError):
                game.expression_value(expression)

    def test_guesses_need_nine_symbols_but_no_equation(self):
        for guess in ("+++++++++", "123456789", "==^*/-+=0", "000000000"):
            self.assertEqual(game.parse_guess(guess), guess)
        for guess in ("abcdefghi", "12345678", "1234567890", 123456789, "1 3456789"):
            with self.subTest(guess=guess), self.assertRaises(ValueError):
                game.parse_guess(guess)
        self.assertEqual(game._action('{"equation":"12*12=144"}', "equation"), "12*12=144")
        self.assertFalse(game._accepts('{"equation":"12*12=144","other":0}', "equation"))

    def test_duplicate_feedback_consumes_green_then_leftmost_yellow(self):
        self.assertEqual(game.feedback("1122==+++", "1211+1=++"),
                         ["green", "yellow", "yellow", "red", "yellow", "red", "yellow", "green", "green"])
        self.assertEqual(game.feedback("111111111", "111111111"), ["green"] * 9)
        self.assertEqual(game.feedback("000000001", "111111111"), ["red"] * 8 + ["green"])

    def test_character_search_uses_only_own_feedback_and_finishes_within_alphabet(self):
        for secret in (*game._FALLBACK_SECRETS, "9=3^2=9+0", "0=0^9^999"):
            history = [{"guess": "999999999", "colors": [], "timeout": True}]
            for turn in range(1, len(game.SYMBOLS) + 1):
                guess = game.next_guess(history)
                colors = game.feedback(secret, guess)
                history.append({"turn": turn, "guess": guess, "colors": colors, "timeout": False})
                if colors == ["green"] * 9:
                    break
            else:
                self.fail(f"Finite symbol search failed: {secret}")
            self.assertEqual(guess, secret)


class GameTests(unittest.TestCase):
    def test_simultaneous_private_guesses_and_real_recipient_pngs(self):
        match = live()
        requests = []
        def query(name, prompt, *args, **kwargs):
            secret_phase = "비공개 설정" in prompt
            own = game.observations(name, match.observations(name))
            requests.append((name, prompt, own, kwargs["images"]))
            other = next(player for player in PLAYERS if player != name)
            self.assertNotIn(SECRETS[other], prompt)
            self.assertTrue(all(SECRETS[other] not in event.content for event in own))
            self.assertTrue(kwargs["images"][0].startswith(b"\x89PNG\r\n\x1a\n"))
            if secret_phase:
                return encode({"equation": SECRETS[name]}), StrategyNote(text=f"PRIVATE-{name}")
            self.assertFalse(rows(match, "signal_guess"))
            return encode({"guess": SECRETS[other] if name == "A" else "000000000"}), StrategyNote(text=f"PRIVATE-{name}")
        with patch.object(match, "_query", side_effect=query):
            result = game.play(match)
        self.assertEqual(result, {"winner": "A", "rounds": 1, "replays": 0, "duels": 1})
        self.assertEqual(len(requests), 4)
        events = match.events
        guess_positions = [index for index, event in enumerate(events) if event.msg_type == "signal_guess"]
        feedback_positions = [index for index, event in enumerate(events) if event.msg_type == "signal_feedback"]
        self.assertLess(max(guess_positions), min(feedback_positions))
        for event in events:
            if event.msg_type in {"signal_secret", "signal_guess", "signal_feedback", "decision_note"}:
                self.assertEqual(event.visible_to, [event.agent_name])
        public = [event for event in events if event.visible_to == "all"]
        self.assertEqual(public[-1].msg_type, "signal_round_result")
        self.assertEqual(json.loads(public[-1].content)["secrets"], SECRETS)
        self.assertIsNone(match.model_observations)
        view = game.board("A", SECRETS["A"], rows(match, "signal_feedback")[:1])
        self.assertTrue(b64decode(view["image"].partition(",")[2]).startswith(b"\x89PNG\r\n\x1a\n"))

    def test_timeout_setup_uses_hidden_fallback_and_late_exact_guess_has_no_hint(self):
        match = live()
        original = match.decide_together
        def timed(phase, decisions, **kwargs):
            replies = original(phase, decisions, **kwargs)
            kwargs["response_times"].update(A=300_000_000_001, B=300_000_000_000)
            return replies
        match.decide_together = timed
        def query(name, prompt, *args, **kwargs):
            if "비공개 설정" in prompt:
                return encode({"equation": SECRETS["A"]}), StrategyNote()
            return encode({"guess": SECRETS["A"] if name == "A" else game._FALLBACK_SECRETS[0]}), StrategyNote()
        with patch.object(match.policy, "choice", return_value=game._FALLBACK_SECRETS[0]), patch.object(match, "_query", side_effect=query):
            result = game.play(match)
        self.assertEqual(result["winner"], "B")
        self.assertEqual(rows(match, "signal_secret")[0]["equation"], game._FALLBACK_SECRETS[0])
        self.assertTrue(rows(match, "signal_secret")[0]["timeout"])
        self.assertFalse(rows(match, "signal_secret")[1]["timeout"])
        self.assertEqual(rows(match, "signal_feedback")[0]["colors"], [])
        self.assertTrue(rows(match, "signal_feedback")[0]["timeout"])
        self.assertEqual(rows(match, "signal_feedback")[1]["colors"], ["green"] * 9)

    def test_both_correct_in_same_turn_replay_without_awarding_a_win(self):
        match = live()
        preparations = dict.fromkeys(PLAYERS, 0)
        def query(name, prompt, *args, **kwargs):
            if "비공개 설정" in prompt:
                preparations[name] += 1
                return encode({"equation": SECRETS[name]}), StrategyNote()
            other = next(player for player in PLAYERS if player != name)
            guess = SECRETS[other] if preparations[name] == 1 or name == "A" else "000000000"
            return encode({"guess": guess}), StrategyNote()
        with patch.object(match, "_query", side_effect=query):
            result = game.play(match)
        self.assertEqual((result["winner"], result["replays"], result["rounds"]), ("A", 1, 2))
        outcomes = rows(match, "signal_round_result")
        self.assertEqual([(row["winner"], row["tied"]) for row in outcomes], [(None, True), ("A", False)])
        self.assertEqual([row["duel"] for row in rows(match, "signal_secret")], [1, 1, 2, 2])

    def test_invalid_model_setup_and_spent_budget_still_finish_without_secret_oracle(self):
        match = Match(PLAYERS, 7, models=dict.fromkeys(PLAYERS, object()), live_turns=2)
        with patch.object(match, "_query", return_value=("invalid", StrategyNote())):
            result = game.play(match)
        self.assertIn(result["winner"], PLAYERS)
        self.assertEqual(len(rows(match, "invalid_action")), 2)
        self.assertLessEqual(result["rounds"], 16 * result["duels"])
        self.assertTrue(all(game.parse_equation(row["equation"]) for row in rows(match, "signal_secret")))

    def test_resume_reuses_both_committed_answers_before_any_feedback(self):
        event = Match.event
        def query(name, prompt, *args, **kwargs):
            if "비공개 설정" in prompt:
                return encode({"equation": SECRETS[name]}), StrategyNote(text="private")
            return encode({"guess": SECRETS["B"] if name == "A" else "000000000"}), StrategyNote(text="private")
        with (TemporaryDirectory() as directory, redirect_stdout(StringIO()), redirect_stderr(StringIO()),
              patch.object(Match, "_query", side_effect=query), patch("games.match.monotonic_ns", return_value=5)):
            complete, interrupted = Path(directory) / "complete.jsonl", Path(directory) / "interrupted.jsonl"
            args = ["--players", *PLAYERS, "--seed", "17", "--model", "test", "--model-turns", "20"]
            run_cli(silent, title="수식 신호등 재개", seats=2, argv=[*args, "--output", str(complete)])
            def stop(match, kind, value, **kwargs):
                event(match, kind, value, **kwargs)
                if kind == "signal_guess":
                    raise RuntimeError("committed first guess")
            with patch.object(Match, "event", stop), self.assertRaisesRegex(RuntimeError, "committed first guess"):
                run_cli(silent, title="수식 신호등 재개", seats=2, argv=[*args, "--output", str(interrupted)])
            with patch.object(Match, "_query", side_effect=AssertionError("A committed decision was queried again")):
                run_cli(silent, title="수식 신호등 재개", seats=2, argv=["--resume", "--output", str(interrupted)])
            self.assertEqual(interrupted.read_bytes(), complete.read_bytes())


if __name__ == "__main__":
    unittest.main()
