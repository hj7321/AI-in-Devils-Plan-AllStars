"""Movement validation, queue privacy, deadlines, replay and resume checks."""

from base64 import b64decode
from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from ..match import Match, encode
from ..models import StrategyNote
from ..resume import MatchLog
from . import card_janggi as game


PLAYERS = ("A", "B")


def rows(match, kind):
    return [json.loads(event.content) for event in match.events if event.msg_type == kind]


class LiveMatch(Match):
    def __init__(self, *, durations=None, **kwargs):
        super().__init__(PLAYERS, 17, live_turns=10000, count_calls=lambda: 0, **kwargs)
        self.backends = dict.fromkeys(PLAYERS, object())
        self.calls, self.durations = [], durations or {}

    def decide_together(self, phase, decisions, **kwargs):
        self.phase = phase
        self.defaults = {name: decision.default for name, decision in decisions.items()}
        result = super().decide_together(phase, decisions, **kwargs)
        kwargs["response_times"].update({name: self.durations.get(phase, 0) for name in decisions})
        return result

    def _query(self, name, prompt, *args, **kwargs):
        self.calls.append((name, self.phase, prompt, self.observations(name), kwargs["images"]))
        return self.defaults[name], StrategyNote(text=f"PRIVATE-{name}")


class CardJanggiTest(unittest.TestCase):
    def test_card_orders_are_distinct_exact_subsets_or_permutations(self):
        self.assertEqual(game.parse_order(encode({"cards": list(game.CARDS)})), list(game.CARDS))
        self.assertEqual(game.parse_order(encode({"cards": list(game.CARDS[:4])}), 4), list(game.CARDS[:4]))
        for value in ({"cards": list(game.CARDS[:4])}, {"cards": ["rat"] * 5}, {"cards": []},
                      {"cards": ["rat", "horse", "monkey", "elephant", True]},
                      {"cards": ["rat", "horse", "monkey", "elephant", []]},
                      {"cards": list(game.CARDS), "hint": 1}, [], None):
            with self.subTest(value=value), self.assertRaises(ValueError):
                game.parse_order(encode(value))
        self.assertFalse(game._accepts(game.parse_order, "not json"))

    def test_initial_layout_coordinates_and_public_png(self):
        pieces = game.initial_pieces(PLAYERS)
        self.assertEqual([(p["kind"], p["x"], p["y"]) for p in pieces[:4]],
                         [("king", 3, 6), ("pawn", 2, 6), ("pawn", 3, 5), ("pawn", 4, 6)])
        self.assertEqual([(p["x"], p["y"]) for p in pieces[4:]], [(3, 1), (2, 1), (3, 2), (4, 1)])
        first = {"A": ["rat", "horse", "monkey"], "B": ["giraffe", "elephant"]}
        second = {"A": ["rat", "monkey", "horse"], "B": ["giraffe", "horse"]}
        self.assertEqual(game._png(pieces, PLAYERS, first), game._png(pieces, PLAYERS, second))
        view = game.board(pieces, PLAYERS)
        self.assertEqual(view, game.board(pieces, PLAYERS))
        self.assertEqual(set(view), {"id", "width", "height", "image"})
        self.assertTrue(b64decode(view["image"].partition(",")[2]).startswith(b"\x89PNG\r\n\x1a\n"))

    def test_card_geometry_ownership_bounds_and_elephant_blocking(self):
        pieces = [{"id": "A:K", "player": "A", "kind": "king", "x": 3, "y": 3},
                  {"id": "B:K", "player": "B", "kind": "king", "x": 5, "y": 6}]
        for card, count in (("rat", 4), ("horse", 8), ("monkey", 8), ("elephant", 8), ("giraffe", 4)):
            self.assertEqual(len(game.legal_moves(pieces, "A", card)), count)
        blocker = {"id": "A:P1", "player": "A", "kind": "pawn", "x": 4, "y": 4}
        pieces.append(blocker)
        elephant = game.legal_moves(pieces, "A", "elephant")
        self.assertNotIn({"piece": "A:K", "to": [5, 5]}, elephant)
        self.assertNotIn({"piece": "A:K", "to": [4, 4]}, elephant)
        blocker.update(player="B")
        elephant = game.legal_moves(pieces, "A", "elephant")
        self.assertIn({"piece": "A:K", "to": [4, 4]}, elephant)
        self.assertNotIn({"piece": "A:K", "to": [5, 5]}, elephant)
        blocker.update(x=3, y=4)
        self.assertIn({"piece": "A:K", "to": [3, 5]}, game.legal_moves(pieces, "A", "giraffe"))
        self.assertIn({"piece": "A:K", "to": [4, 5]}, game.legal_moves(pieces, "A", "horse"))
        for action in ({"piece": "B:K", "to": [4, 6]}, {"piece": "A:K", "to": [0, 3]},
                       {"piece": "A:K", "to": [True, 3]}, {"piece": "A:K", "to": [3.0, 2]},
                       {"piece": "A:K", "to": [3, 2], "from": [3, 3]}, {"piece": "A:K", "to": [3, 5]}):
            with self.subTest(action=action), self.assertRaises(ValueError):
                game.parse_move(encode(action), pieces, "A", "rat")

    def test_capture_and_king_home_are_immediate_and_do_not_mutate_input(self):
        pieces = [{"id": "A:K", "player": "A", "kind": "king", "x": 3, "y": 3},
                  {"id": "B:K", "player": "B", "kind": "king", "x": 3, "y": 2}]
        original = encode(pieces)
        after, winner, reason, captured = game.move_piece(pieces, "A", "rat", {"piece": "A:K", "to": [3, 2]}, PLAYERS)
        self.assertEqual((winner, reason, captured), ("A", "capture_king", "B:K"))
        self.assertEqual(len(after), 1)
        self.assertEqual(encode(pieces), original)
        pieces[1].update(x=5, y=5)
        _, winner, reason, _ = game.move_piece(pieces, "A", "giraffe", {"piece": "A:K", "to": [3, 1]}, PLAYERS)
        self.assertEqual((winner, reason), ("A", "enter_home"))
        pieces[0].update(kind="pawn")
        self.assertIsNone(game.move_piece(pieces, "A", "giraffe", {"piece": "A:K", "to": [3, 1]}, PLAYERS)[1])

    def test_scripted_series_is_deterministic_preserves_pieces_and_alternates_first(self):
        match, repeat = Match(PLAYERS, 8, pieces=[0, 0]), Match(PLAYERS, 8, pieces=[0, 0])
        result = game.play(match)
        self.assertEqual(result, game.play(repeat))
        self.assertEqual([event.content for event in match.events], [event.content for event in repeat.events])
        self.assertEqual(match.pieces, {"A": 0, "B": 0})
        self.assertEqual(max(result["scores"].values()), 2)
        self.assertIn(result["rounds"], (2, 3))
        starts = rows(match, "janggi_round")
        for previous, current in zip(starts, starts[1:]):
            self.assertNotEqual(previous["first"], current["first"])
        self.assertFalse(any(event.msg_type == "relationship_update" for event in match.events))
        for invalid in (("A",), ("A", "A"), ("A", "B", "C")):
            with self.assertRaises(ValueError):
                game.play(Match(invalid, 1))

    def test_model_requests_have_images_and_no_enemy_hidden_orders_or_move_candidates(self):
        match = LiveMatch()
        game.play(match)
        for name, phase, prompt, history, images in match.calls:
            self.assertTrue(images[0].startswith(b"\x89PNG"))
            self.assertNotIn("legal_moves", prompt)
            self.assertNotIn("승리 가능한", prompt)
            for event in history:
                self.assertTrue(event.visible_to == "all" or name in event.visible_to)
                if event.msg_type == "janggi_order":
                    self.assertEqual(event.agent_name, name)
            if phase == "janggi_order":
                self.assertIn("180초", prompt)
        self.assertTrue(all(event.visible_to == [event.agent_name] for event in match.events if event.msg_type == "janggi_order"))
        self.assertTrue(all("cards" not in data for data in rows(match, "janggi_card")))

    def test_move_deadline_delegates_control_only_after_ninety_seconds(self):
        for duration, timeout in ((90_000_000_000, False), (90_000_000_001, True)):
            match = LiveMatch(durations={"janggi_move": duration})
            def stop(event):
                if event.msg_type == "janggi_move":
                    raise RuntimeError("first move")
            match.on_event = stop
            with self.assertRaisesRegex(RuntimeError, "first move"):
                game.play(match)
            move = rows(match, "janggi_move")[0]
            self.assertEqual(move["timeout"], timeout)
            self.assertEqual(move["controller"] != move["player"], timeout)
            self.assertEqual(any(phase == "janggi_penalty" for _, phase, *_ in match.calls), timeout)

    def test_order_timeout_uses_valid_private_queue_and_four_card_first_follower(self):
        match = LiveMatch(durations={"janggi_order": 180_000_000_001})
        def stop(event):
            if event.msg_type == "janggi_card":
                raise RuntimeError("orders set")
        match.on_event = stop
        with self.assertRaisesRegex(RuntimeError, "orders set"):
            game.play(match)
        orders = rows(match, "janggi_order")
        self.assertCountEqual([len(row["cards"]) for row in orders], [4, 5])
        self.assertTrue(all(row["timeout"] for row in orders))
        self.assertTrue(all(len(row["cards"]) == len(set(row["cards"])) for row in orders))

    def test_no_move_consumes_card_and_repetition_replays_without_awarding_points(self):
        match = Match(PLAYERS, 3)
        original = game.legal_moves
        calls = 0
        def blocked_once(*args):
            nonlocal calls
            calls += 1
            return [] if calls == 1 else original(*args)
        # Hold only the repetition key constant for three turns, then use real states.
        original_key = game.position_key
        seen = 0
        def repeated(*args):
            nonlocal seen
            seen += 1
            return "same" if seen <= 3 else original_key(*args)
        with patch.object(game, "legal_moves", side_effect=blocked_once), patch.object(game, "position_key", side_effect=repeated):
            result = game.play(match)
        self.assertTrue(rows(match, "janggi_pass"))
        first = rows(match, "janggi_round_result")[0]
        self.assertIsNone(first["winner"])
        self.assertEqual(first["reason"], "threefold_repetition")
        self.assertEqual(first["scores"], {"A": 0, "B": 0})
        starts = rows(match, "janggi_round")
        self.assertEqual(starts[0]["round"], starts[1]["round"])
        self.assertEqual(starts[1]["replay"], 1)
        self.assertNotEqual(starts[0]["first"], starts[1]["first"])
        for previous, current in zip(starts, starts[1:]):
            self.assertNotEqual(previous["first"], current["first"])
        self.assertGreaterEqual(result["replays"], 1)
        orders = [row for row in rows(match, "janggi_order") if row["replay"] == 0]
        player = rows(match, "janggi_pass")[0]["player"]
        own = [row["cards"] for row in orders if row["player"] == player]
        self.assertEqual(own[1], own[0][1:])

    def test_saved_decisions_and_private_queues_replay_without_new_queries(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            header = {"type": "match", "game": "카드 장기", "players": list(PLAYERS), "seed": 17}
            def record(log):
                def write(event):
                    log.write({"type": "event", **asdict(event), "model_calls": 0})
                    if event.msg_type == "janggi_move":
                        raise RuntimeError("first move committed")
                return write
            with MatchLog(path) as log:
                log.write(header)
                with self.assertRaisesRegex(RuntimeError, "first move committed"):
                    game.play(LiveMatch(resume_log=log, on_event=record(log)))
                log.write({"type": "interrupted", "model_calls": 0})
            before = path.read_bytes()
            with MatchLog(path, resume=True) as log:
                log.write(header)
                match = LiveMatch(resume_log=log, on_event=record(log))
                with self.assertRaisesRegex(RuntimeError, "first move committed"):
                    game.play(match)
                log.write({"type": "interrupted", "model_calls": 0})
            self.assertEqual(match.calls, [])
            self.assertEqual(path.read_bytes(), before)


if __name__ == "__main__":
    unittest.main()
