"""Independent mask, placement, proof, deadline, image and replay checks."""

from dataclasses import asdict
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from ..match import Match, encode
from ..models import StrategyNote
from ..resume import MatchLog
from . import color_link as game


PLAYERS = ("P01", "P02")
CELLS = [[x, y] for y in range(1, 8) for x in range(1, 8)]
# Independent transcription of /tmp/color-link-viewer-masks.json, not an import of
# the implementation constants. Dot means playable in the viewer reconstruction.
VIEWER_BOARDS = (
    (9, 9, 81, (".........",) * 9, {"X": [[2, 2], [3, 7]], "Y": [[7, 2], [2, 4]]}),
    (11, 11, 74, ("...........", ".#########.", ".#.......#.", ".#.##.##.#.", ".#.#...#.#.",
                  ".#.#.#.#.#.", ".#.#...#.#.", ".#.#####.#.", ".#.......#.", ".####.####.",
                  "..........."), {}),
    (11, 11, 61, ("####.......", "#####......", "######.....", "#####......", "####.......",
                  "###.....#..", "##.....###.", "#.....#####", ".....######", "....#######",
                  "...########"), {"X": [[11, 1], [1, 11]]}),
    (10, 11, 110, ("..........",) * 11, {}),
    (9, 11, 93, (".........",) * 5 + (".###.###.",) + (".........",) * 5,
     {"X": [[3, 2], [8, 10]], "Y": [[7, 3], [2, 9]]}),
)


def rows(match, kind):
    return [json.loads(event.content) for event in match.events if event.msg_type == kind]


def line(y, start=1, stop=6):
    return [[x, y] for x in range(start, stop + 1)]


def piece(color, x, y):
    return {"color": color, "x": x, "y": y}


def provable_first(cells, pieces):
    """A test witness, supplied as a mocked model answer, not production advice."""
    occupied = {(p["x"], p["y"]) for p in pieces}
    for x, y in cells:
        if (x, y) not in occupied:
            candidate = piece("A", x, y)
            paths = game.scripted_proof(cells, [*pieces, candidate])
            if game.check_proof(cells, [*pieces, candidate], paths)[0]:
                return {"place": [candidate]}
    raise AssertionError("The reconstructed board needs one provable opening for this test.")


class ControlledMatch(Match):
    def __init__(self, *, proof=True, choice="second", durations=None, **kwargs):
        super().__init__(PLAYERS, 2, live_turns=1000, count_calls=lambda: 0, **kwargs)
        self.backends = dict.fromkeys(PLAYERS, object())
        self.calls, self.proof, self.choice, self.durations = [], proof, choice, durations or {}

    def decide_together(self, phase, decisions, **kwargs):
        self.phase = phase
        self.defaults = {name: decision.default for name, decision in decisions.items()}
        replies = super().decide_together(phase, decisions, **kwargs)
        kwargs["response_times"].update({name: self.durations.get(phase, 0) for name in decisions})
        return replies

    def _query(self, name, prompt, *args, **kwargs):
        images = kwargs["images"]
        self.calls.append((name, self.phase, prompt, self.observations(name), images))
        if self.phase == "link_first":
            reply = self.choice
        else:
            start = rows(self, "link_round")[-1]
            current = next(json.loads(e.content)["pieces"] for e in reversed(self.events)
                           if e.msg_type in {"link_round", "link_placement"})
            if self.phase == "link_place":
                turn = rows(self, "link_turn")[-1]["turn"]
                reply = encode(provable_first(start["cells"], current) if turn == 1 else {"challenge": True})
            else:
                paths = game.scripted_proof(start["cells"], current) if self.proof else {}
                reply = encode({"paths": paths})
        return reply, StrategyNote(text=f"PRIVATE-{name}")


def stop_at(kind, *, number=1):
    count = 0
    def stop(event):
        nonlocal count
        if event.msg_type == kind:
            count += 1
            if count == number:
                raise RuntimeError("test checkpoint")
    return stop


class ColorLinkTest(unittest.TestCase):
    def test_viewer_reconstruction_dimensions_masks_fixed_endpoints_and_initial_proofs(self):
        names, masks = set(), set()
        for number, (width, height, count, mask, expected_fixed) in enumerate(VIEWER_BOARDS, 1):
            view = game.layout(number)
            self.assertEqual((view["width"], view["height"]), (width, height))
            allowed = set(map(tuple, view["cells"]))
            expected = {(x, y) for y, row in enumerate(mask, 1) for x, cell in enumerate(row, 1) if cell == "."}
            self.assertEqual(allowed, expected)
            self.assertEqual(len(allowed), count)
            reached = {next(iter(allowed))}
            pending = list(reached)
            while pending:
                x, y = pending.pop()
                for cell in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
                    if cell in allowed and cell not in reached:
                        reached.add(cell)
                        pending.append(cell)
            self.assertEqual(reached, allowed)
            fixed = view["fixed"]
            self.assertCountEqual(fixed, [piece(color, x, y) for color, ends in expected_fixed.items() for x, y in ends])
            self.assertTrue(all((p["x"], p["y"]) in allowed for p in fixed))
            proof = game.scripted_proof(view["cells"], fixed)
            self.assertEqual(game.check_proof(view["cells"], fixed, proof), (True, "connected"))
            names.add(view["name"])
            masks.add(frozenset(allowed))
        self.assertEqual(len(names), 5)
        self.assertEqual(len(masks), 5)

    def test_first_one_later_two_distinct_colors_and_strict_challenge_boolean(self):
        fixed = [piece(color, x, y) for color, y in (("X", 2), ("Y", 6)) for x in (1, 7)]
        self.assertEqual(game.placement_count(CELLS, fixed, first=True), 1)
        self.assertEqual(game.placement_count(CELLS, fixed), 2)
        first = {"place": [piece("A", 1, 1)]}
        later = {"place": [piece("A", 1, 1), piece("B", 2, 1)]}
        self.assertEqual(game.parse_action(encode(first), CELLS, fixed, 1, False), first)
        self.assertEqual(game.parse_action(encode(later), CELLS, fixed, 2, True), later)
        self.assertEqual(game.parse_action('{"challenge":true}', CELLS, fixed, 2, True), {"challenge": True})
        invalid = [{"challenge": value} for value in (1, 1.0, False, "true", None)]
        invalid += [{"challenge": True, "place": []}, first, {"place": [piece("A", 1, 1), piece("A", 2, 1)]},
                    {"place": [piece("A", 1, 1), piece("B", 1, 1)]},
                    {"place": [piece("A", True, 1), piece("B", 2, 1)]},
                    {"place": [piece("A", 1, 1.0), piece("B", 2, 1)]},
                    {"place": [piece("X", 1, 1), piece("B", 2, 1)]},
                    {"place": [piece("A", 1, 2), piece("B", 2, 1)]}]
        for action in invalid:
            with self.subTest(action=action), self.assertRaises(ValueError):
                game.parse_action(encode(action), CELLS, fixed, 2, True)
        self.assertFalse(game.accepts(game.parse_action, '{"challenge":true}', CELLS, fixed, 1, False))
        self.assertFalse(game.accepts(game.parse_action, "not json", CELLS, fixed, 2, True))
        self.assertFalse(game.accepts(game.parse_action, encode(first), [[2, 1]], [], 1, False))
        used = [piece("A", 1, 2), piece("A", 2, 2)]
        self.assertFalse(game.accepts(game.parse_action, encode(first), CELLS, used, 1, False))

    def test_inventory_single_remaining_piece_and_one_color_cannot_fill_a_two_color_turn(self):
        used = [piece(color, index % 7 + 1, index // 7 + 1)
                for index, color in enumerate(color for color in game.COLORS[:-1] for _ in range(2))]
        self.assertEqual(game.placement_count(CELLS, used), 0)
        used.append(piece("N", 6, 6))
        self.assertEqual(game.placement_count(CELLS, used), 1)
        self.assertEqual(game.remaining(used)["N"], 1)
        used.append(piece("N", 7, 7))
        self.assertEqual(game.placement_count(CELLS, used), 0)
        self.assertEqual(game.parse_action('{"challenge":true}', CELLS, used, 0, True), {"challenge": True})

    def test_constructive_proof_all_colors_unknown_singleton_and_unused_cells(self):
        pieces = [piece("A", 1, 1), piece("A", 6, 1), piece("B", 1, 3)]
        paths = {"A": line(1), "B": line(3)}
        self.assertEqual(game.check_proof(CELLS, pieces, paths), (True, "connected"))
        self.assertLess(sum(map(len, paths.values())), len(CELLS))
        self.assertEqual(game.check_proof(CELLS, pieces, {color: path[::-1] for color, path in paths.items()}),
                         (True, "connected"))
        for proof in ({"A": line(1)}, {**paths, "C": line(5)}):
            self.assertEqual(game.check_proof(CELLS, pieces, proof), (False, "missing_colors"))
        self.assertEqual(game.parse_proof(encode({"paths": paths})), paths)
        for value in ({"paths": []}, {"paths": paths, "extra": 0}, None, []):
            self.assertFalse(game.accepts(game.parse_proof, encode(value)))

    def test_proof_rejects_short_diagonal_blocked_overlap_and_wrong_endpoints(self):
        endpoints = [piece("A", 1, 1), piece("A", 6, 1)]
        self.assertEqual(game.check_proof(CELLS, endpoints, {"A": line(1, 1, 5)}), (False, "invalid_path"))
        diagonal = [[1, 1], [2, 2], [3, 2], [4, 2], [5, 2], [6, 2]]
        self.assertEqual(game.check_proof(CELLS, [piece("A", 1, 1), piece("A", 6, 2)], {"A": diagonal}),
                         (False, "not_adjacent"))
        self.assertEqual(game.check_proof([p for p in CELLS if p != [3, 1]], endpoints, {"A": line(1)}),
                         (False, "blocked_or_overlap"))
        repeated = [[1, 1], [2, 1], [3, 1], [2, 1], [3, 1], [4, 1], [5, 1], [6, 1]]
        self.assertEqual(game.check_proof(CELLS, endpoints, {"A": repeated}), (False, "blocked_or_overlap"))
        self.assertEqual(game.check_proof(CELLS, endpoints, {"A": line(1, 2, 7)}), (False, "wrong_endpoints"))
        crossed = [piece("A", 1, 3), piece("A", 6, 3), piece("B", 3, 1), piece("B", 3, 6)]
        self.assertEqual(game.check_proof(CELLS, crossed, {"A": line(3), "B": [[3, y] for y in range(1, 7)]}),
                         (False, "blocked_or_overlap"))
        occupied = [*endpoints, piece("B", 3, 1)]
        self.assertEqual(game.check_proof(CELLS, occupied, {"A": line(1), "B": line(2, 3, 7) + [[7, 3]]}),
                         (False, "occupied_endpoint"))
        for coordinate in ([True, 1], [1.0, 1], [None, 1], [1], "1,1"):
            self.assertEqual(game.check_proof(CELLS, endpoints, {"A": [coordinate, *line(1)[1:]]}),
                             (False, "invalid_path"))

    def test_challenge_defender_success_failure_and_exact_deadlines(self):
        for proof, duration, valid in ((True, 300_000_000_000, True),
                                       (True, 300_000_000_001, False), (False, 0, False)):
            match = ControlledMatch(proof=proof, durations={"link_prove": duration},
                                    on_event=stop_at("link_round_result"))
            with self.assertRaisesRegex(RuntimeError, "test checkpoint"):
                game.play(match)
            challenge, outcome, result = (rows(match, kind)[0] for kind in ("link_challenge", "link_proof", "link_round_result"))
            self.assertEqual(outcome["valid"], valid)
            self.assertEqual(result["winner"], challenge["defender"] if valid else challenge["challenger"])
            self.assertEqual(outcome["timeout"], duration > 300_000_000_000)
            if duration > 300_000_000_000:
                self.assertEqual(result["reason"], "proof_timeout")
        for duration, late in ((180_000_000_000, False), (180_000_000_001, True)):
            match = ControlledMatch(durations={"link_place": duration}, on_event=stop_at("link_round_result"))
            with self.assertRaisesRegex(RuntimeError, "test checkpoint"):
                game.play(match)
            result = rows(match, "link_round_result")[0]
            self.assertEqual(result["reason"] == "placement_timeout", late)
            if late:
                self.assertFalse(rows(match, "link_placement"))
                self.assertNotEqual(result["winner"], rows(match, "link_round")[0]["first"])

    def test_previous_loser_chooses_first_second_and_late_choice_defaults_to_first(self):
        for choice, duration, loser_first in (("first", 0, True), ("second", 180_000_000_000, False),
                                              ("second", 180_000_000_001, True)):
            match = ControlledMatch(choice=choice, durations={"link_first": duration},
                                    on_event=stop_at("link_round", number=2))
            with self.assertRaisesRegex(RuntimeError, "test checkpoint"):
                game.play(match)
            first_result = rows(match, "link_round_result")[0]
            loser = next(player for player in PLAYERS if player != first_result["winner"])
            self.assertEqual(rows(match, "link_round")[1]["first"] == loser, loser_first)
            chooser = [name for name, phase, *_ in match.calls if phase == "link_first"]
            self.assertEqual(chooser, [loser])

    def test_three_round_wins_images_and_visible_model_observations(self):
        match = ControlledMatch()
        result = game.play(match)
        self.assertEqual(result["rounds"], 3)
        self.assertEqual(sorted(result["scores"].values()), [0, 3])
        self.assertEqual(result["winner"], rows(match, "link_round")[0]["first"])
        self.assertEqual(len(rows(match, "link_challenge")), 3)
        self.assertEqual(len(rows(match, "link_proof")), 3)
        self.assertEqual(match.pieces, dict.fromkeys(PLAYERS, 1))
        for name, phase, prompt, history, images in match.calls:
            self.assertTrue(images[0].startswith(b"\x89PNG\r\n\x1a\n"))
            self.assertNotIn("scripted_proof", prompt)
            self.assertNotIn('"paths":{', prompt if phase == "link_place" else "")
            self.assertTrue(all(e.visible_to == "all" or name in e.visible_to for e in history))
        self.assertEqual(game.board_image(CELLS, []), game.board_image(CELLS, []))
        self.assertNotEqual(game.board_image(CELLS, []), game.board_image(CELLS, [piece("A", 1, 1)]))
        for invalid in (("A",), ("A", "A"), ("A", "B", "C")):
            with self.assertRaises(ValueError):
                game.play(Match(invalid, 1))

    def test_scripted_seeded_games_finish_on_the_viewer_board_sequence(self):
        for seed in range(5):
            with self.subTest(seed=seed):
                match = Match(PLAYERS, seed)
                result = game.play(match)
                self.assertIn(result["rounds"], (3, 4, 5))
                self.assertEqual(result["scores"][result["winner"]], 3)
                self.assertEqual(sum(result["scores"].values()), result["rounds"])
                for view, (width, height, count, *_) in zip(rows(match, "link_round"), VIEWER_BOARDS):
                    self.assertEqual((view["width"], view["height"], len(view["cells"])), (width, height, count))
                self.assertTrue(all(row["turns"] <= 16 for row in rows(match, "link_round_result")))

    def test_interruption_after_private_proof_answer_resumes_to_identical_public_result(self):
        baseline = ControlledMatch()
        expected = game.play(baseline)
        with TemporaryDirectory() as directory:
            path = Path(directory) / "events.jsonl"
            header = {"type": "match", "game": "컬러 링크", "players": list(PLAYERS), "seed": 2}
            def record(log, interrupt=False):
                def write(event):
                    log.write({"type": "event", **asdict(event), "model_calls": 0})
                    if interrupt and event.msg_type == "action" and json.loads(event.content)["phase"] == "link_prove":
                        raise RuntimeError("proof answer committed")
                return write
            with MatchLog(path) as log:
                log.write(header)
                interrupted = ControlledMatch(resume_log=log, on_event=record(log, True))
                with self.assertRaisesRegex(RuntimeError, "proof answer committed"):
                    game.play(interrupted)
                log.write({"type": "interrupted", "model_calls": 0})
            with MatchLog(path, resume=True) as log:
                log.write(header)
                resumed = ControlledMatch(resume_log=log, on_event=record(log))
                actual = game.play(resumed)
                log.write({"type": "result", "model_calls": 0})
            self.assertEqual(actual, expected)
            self.assertEqual([(e.msg_type, e.content, e.visible_to) for e in resumed.events],
                             [(e.msg_type, e.content, e.visible_to) for e in baseline.events])
            self.assertEqual(len(interrupted.calls) + len(resumed.calls), len(baseline.calls))


if __name__ == "__main__":
    unittest.main()
