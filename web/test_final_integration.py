"""Separate final games preserve cumulative scores and portable private replays."""

from contextlib import nullcontext, redirect_stderr, redirect_stdout
from io import StringIO
import json
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from games.match import DAY_SIX_MAIN, DAY_SIX_PRISON, FINAL_ONE, FINAL_TWO, FINAL_THREE, encode, inherited_players, run_cli

from . import test_gradation_integration as gradation
from .export_replays import encode_rows, export_replays
from .spectator import CASE_STAGES, case_catalog, find_matches, next_match, read_match


TITLES = (FINAL_ONE, FINAL_TWO, FINAL_THREE)
KINDS = ("card_janggi", "color_link", "equation_traffic_light")


class FinalCampaignTest(unittest.TestCase):
    def setUp(self):
        fixture = gradation.GradationCampaignTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.source, self.output, self.campaign = fixture.source, fixture.output, fixture.campaign
        self.main, self.prison, self.players = fixture.main, fixture.log, ["P01", "P11"]
        self.logs = [self.campaign / f"final{number}/events.jsonl" for number in range(1, 4)]
        self.headers, self.events, self.results, self.translations = [], [], [], []
        scores = [{"P01": 0, "P11": 0}, {"P01": 1, "P11": 0}, {"P01": 1, "P11": 1}, {"P01": 2, "P11": 1}]
        games = [{"game": i + 1, "kind": kind, "winner": winner, "rounds": i + 2}
                 for i, (kind, winner) in enumerate(zip(KINDS, ("P01", "P11", "P01"), strict=True))]
        for index, log in enumerate(self.logs):
            log.parent.mkdir()
            self.headers.append({
                "type": "match", "game": TITLES[index], "players": self.players, "seed": 17,
                "pieces": dict.fromkeys(self.players, 0), "final_scores": scores[index],
                **({"from_main": str(self.main), "from_prison": str(self.prison)} if index == 0 else
                   {"from_match": str(self.logs[index - 1])}),
                "model": "gpt-6-luna", "effort": "medium", "provider": "codex", "model_players": self.players,
                "model_overrides": {"P11": {"provider": "openai", "model": "gpt-6.1-sol", "effort": "low"}},
                "image_model": "vision-base", "image_model_overrides": {"P11": "vision-sol"},
                "image_effort_overrides": {"P11": "low"}, "allow_review": False, "model_turn_limit": 100,
            })
            payloads = [("final_setup", "all", {"players": self.players, "scores": scores[index]}),
                        ("final_game", "all", {"game": index + 1, "kind": KINDS[index], "name": TITLES[index].split(" · ")[1]})]
            translations = [{"turn": 1, "fields": {"name": ("Card Janggi", "Color Link", "Equation Traffic Light")[index]}}]
            if index == 0:
                payloads += [("janggi_order", ["P01"], {"game": 1, "player": "P01", "cards": [1, 7, 3]}),
                             ("decision_note", ["P01"], {"phase": "janggi_move", "note": "내 카드 순서를 숨긴다"})]
                translations.append({"turn": 3, "fields": {"note": "Keep my card order secret."}})
            elif index == 1:
                payloads += [("link_round", "all", {"game": 2, "round": 1, "width": 9, "height": 9, "cells": [[1, 1], [9, 9]]})]
            else:
                payloads += [("signal_secret", ["P01"], {"game": 3, "player": "P01", "equation": "1=1^99999", "timeout": False}),
                             ("signal_guess", ["P11"], {"game": 3, "player": "P11", "guess": "999999999"}),
                             ("signal_feedback", ["P11"], {"game": 3, "player": "P11", "guess": "999999999",
                                                              "colors": ["red"] * 4 + ["green"] * 5, "timeout": False})]
            payloads.append(("final_game_result", "all", {**games[index], "scores": scores[index + 1]}))
            if index == 2:
                payloads.append(("final_finish", "all", {"winner": "P01", "runner_up": "P11", "scores": scores[-1]}))
            self.events.append([{"type": "event", "turn": turn, "msg_type": kind,
                                 "agent_name": visible[0] if isinstance(visible, list) else "System",
                                 "visible_to": visible, "content": encode(data)}
                                for turn, (kind, visible, data) in enumerate(payloads)])
            self.results.append({
                "type": "result", "winner": games[index]["winner"], "ranking": self.players,
                "ranking_groups": [["P01"], ["P11"]], "finalists": self.players,
                "survivors": ["P01"] if index == 2 else self.players, "eliminated": ["P11"] if index == 2 else [],
                "pieces": self.headers[index]["pieces"], "scores": scores[index + 1], "model_calls": 14 + index,
                "games": games[:index + 1], "series_complete": index == 2,
                **({"runner_up": "P11"} if index == 2 else {}),
            })
            self.translations.append(translations)
            self.write(index)

    def write(self, index, *, complete=True):
        self.logs[index].write_text(encode_rows([self.headers[index], *self.events[index],
                                                *([self.results[index]] if complete else [])]), encoding="utf-8")
        self.logs[index].with_name("events.en.jsonl").write_text(encode_rows(self.translations[index]), encoding="utf-8")

    def test_three_games_extend_chain_with_portable_links_and_model_settings(self):
        before = {path: path.read_bytes() for path in self.campaign.rglob("*.jsonl")}
        export_replays([self.campaign], self.source, self.output)
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        case, = case_catalog(self.output)
        self.assertEqual(len(case["matches"]), 15)
        self.assertEqual(len(case["exile_matches"]), 5)
        self.assertEqual([match["game"] for match in case["matches"][-5:]], [DAY_SIX_MAIN, DAY_SIX_PRISON, *TITLES])
        self.assertEqual(CASE_STAGES[-3:], tuple(title.split(" · ")[0] for title in TITLES))
        self.assertEqual(case["matches"][-1]["model_counts"], [
            {"model": "gpt-6-luna", "effort": "medium", "count": 1, "provider": "codex", "image_model": "vision-base"},
            {"model": "gpt-6.1-sol", "effort": "low", "count": 1, "provider": "openai", "image_model": "vision-sol"},
        ])
        runs = find_matches(self.output)
        for previous, following in (("day6-main", "day6-prison"), ("day6-prison", "final1"), ("final1", "final2"), ("final2", "final3")):
            self.assertEqual(next_match(self.output, runs, f"matches/example/{previous}")["id"], f"matches/example/{following}")
        self.assertIsNone(next_match(self.output, runs, "matches/example/final3"))
        for index in range(3):
            exported = runs[f"matches/example/final{index + 1}"]
            records = [json.loads(line) for line in exported.read_text().splitlines()]
            links = ({"from_main": "matches/example/day6-main/events.jsonl", "from_prison": "matches/example/day6-prison/events.jsonl"}
                     if index == 0 else {"from_match": f"matches/example/final{index}/events.jsonl"})
            self.assertEqual(records[0], {**self.headers[index], **links})
            self.assertEqual(records[1:-1], self.events[index])
            self.assertEqual(records[-1], self.results[index])
            self.assertEqual({path.name for path in exported.parent.iterdir()}, {"events.jsonl", "events.en.jsonl"})

    def test_bilingual_games_preserve_private_owners_and_initial_series_scores(self):
        export_replays([self.campaign], self.source, self.output)
        runs = find_matches(self.output)
        for index in range(3):
            for language in ("ko", "en"):
                replay = read_match(runs[f"matches/example/final{index + 1}"], language=language)
                self.assertEqual((replay["game"], replay["players"], replay["complete"]), (TITLES[index], self.players, True))
                for field in ("model", "effort", "provider", "model_players", "model_overrides", "image_model",
                              "image_model_overrides", "image_effort_overrides", "final_scores"):
                    self.assertEqual(replay[field], self.headers[index][field])
                for turn, source in enumerate(self.events[index]):
                    event = replay["steps"][turn]["events"][0]
                    self.assertEqual(event["content"], source["content"])
                    self.assertEqual(event["visible_to"], source["visible_to"])
                self.assertEqual(json.loads(replay["steps"][-1]["events"][0]["content"]), self.results[index])
                if language == "en":
                    for translation in self.translations[index]:
                        self.assertEqual(replay["steps"][translation["turn"]]["events"][0]["translation"], {"fields": translation["fields"]})

    def test_two_zero_series_exports_two_games_without_a_third(self):
        for path in self.logs[2].parent.iterdir():
            path.unlink()
        self.results[1].update(winner="P01", scores={"P01": 2, "P11": 0}, series_complete=True,
                               runner_up="P11", survivors=["P01"], eliminated=["P11"])
        self.results[1]["games"][-1] = {**self.results[1]["games"][-1], "winner": "P01"}
        self.write(1)
        export_replays([self.campaign], self.source, self.output)
        case, = case_catalog(self.output)
        self.assertEqual(len(case["matches"]), 14)
        self.assertEqual(case["matches"][-1]["game"], TITLES[1])
        runs = find_matches(self.output)
        self.assertNotIn("matches/example/final3", runs)
        self.assertIsNone(next_match(self.output, runs, "matches/example/final2"))
        result = json.loads(runs["matches/example/final2"].read_text().splitlines()[-1])
        self.assertTrue(result["series_complete"])
        self.assertEqual(result["runner_up"], "P11")

    def test_first_game_inherits_finalists_balances_and_filters_eliminated_model_overrides(self):
        main = [json.loads(line) for line in self.main.read_text().splitlines()]
        main[-1]["pieces"].update(P01=7, P11=8, P12=3)
        self.main.write_text(encode_rows(main), encoding="utf-8")
        prison = [json.loads(line) for line in self.prison.read_text().splitlines()]
        prison[0]["pieces"], prison[-1]["pieces"] = {"P11": 8, "P12": 3}, {"P11": 11, "P12": 3}
        self.prison.write_text(encode_rows(prison), encoding="utf-8")
        self.assertEqual(inherited_players(self.main, DAY_SIX_MAIN, self.prison)[:2], (self.players, [7, 11]))
        output = self.campaign.parent.parent.parent / "cli-final1.jsonl"
        def complete(match):
            match.relationship_reviews_enabled = False
            self.assertEqual(list(match.players), self.players)
            self.assertEqual(match.pieces, {"P01": 7, "P11": 11})
            self.assertEqual(set(match.models), set(self.players))
            return {key: value for key, value in self.results[0].items() if key != "type"} | {"pieces": match.pieces.copy()}
        with (redirect_stdout(StringIO()), redirect_stderr(StringIO()),
              patch("games.match.open_model", side_effect=lambda *args, **kwargs: nullcontext(SimpleNamespace(calls=0))) as opened):
            run_cli(complete, title=TITLES[0], seats=2, previous_main=DAY_SIX_MAIN, after_prison=True, argv=[
                "--from-main", str(self.main), "--from-prison", str(self.prison), "--output", str(output),
                "--model", "gpt-6-luna", "--effort", "medium", "--model-turns", "100", "--no-allow-review",
                "--player-model", "P11:openai:gpt-6.1-sol:low", "--player-model", "P12:codex:gpt-6.1-sol:high",
                "--image-model", "vision-base", "--image-model-for", "openai:gpt-6.1-sol:low:vision-sol:low",
            ])
        header = json.loads(output.read_text().splitlines()[0])
        self.assertEqual(header["players"], self.players)
        self.assertEqual(header["pieces"], {"P01": 7, "P11": 11})
        self.assertEqual(header["model_overrides"], self.headers[0]["model_overrides"])
        self.assertEqual(header["image_model_overrides"], {"P11": "vision-sol"})
        self.assertEqual(header["image_effort_overrides"], {"P11": "low"})
        self.assertEqual(opened.call_count, 2)

    def test_second_game_cli_inherits_only_completed_first_game_and_initial_series_scores(self):
        output = self.campaign.parent.parent.parent / "cli-final2.jsonl"
        def complete(match):
            match.relationship_reviews_enabled = False
            self.assertEqual(list(match.players), self.players)
            self.assertEqual(match.pieces, self.headers[0]["pieces"])
            self.assertEqual(match.previous_result, self.results[0])
            return {key: value for key, value in self.results[1].items() if key != "type"}
        with redirect_stdout(StringIO()), redirect_stderr(StringIO()):
            run_cli(complete, title=FINAL_TWO, seats=2, previous_match=FINAL_ONE,
                    argv=["--from-match", str(self.logs[0]), "--output", str(output)])
        header = json.loads(output.read_text().splitlines()[0])
        self.assertEqual(header["from_match"], str(self.logs[0]))
        self.assertEqual(header["final_scores"], {"P01": 1, "P11": 0})
        self.assertEqual(header["players"], self.players)
        self.assertNotIn("from_main", header)
        self.assertNotIn("from_prison", header)

    def test_missing_or_wrong_predecessors_cannot_enter_chain_or_export(self):
        for index, field, value in ((0, "from_main", str(self.prison)), (0, "from_prison", str(self.main)),
                                    (1, "from_match", str(self.prison)), (2, "from_match", str(self.logs[0]))):
            original = self.headers[index].copy()
            for replacement in (value, None):
                with self.subTest(game=index + 1, field=field, replacement=replacement):
                    self.headers[index] = original.copy()
                    if replacement is None:
                        self.headers[index].pop(field)
                    else:
                        self.headers[index][field] = replacement
                    self.write(index)
                    self.assertEqual(len(case_catalog(self.source)[0]["matches"]), 12 + index)
                    with self.assertRaisesRegex(ValueError, field):
                        export_replays([self.campaign], self.source, self.output)
                    self.assertFalse(self.output.exists())
            self.headers[index] = original
            self.write(index)

    def test_in_progress_second_game_stays_navigable_and_blocks_later_export(self):
        self.write(1, complete=False)
        case, = case_catalog(self.source)
        self.assertEqual(len(case["matches"]), 14)
        self.assertEqual((case["matches"][-1]["game"], case["matches"][-1]["status"]), (TITLES[1], "in_progress"))
        self.assertEqual(next_match(self.source, find_matches(self.source), "matches/example/final1")["id"], "matches/example/final2")
        with self.assertRaisesRegex(ValueError, "completed full match"):
            export_replays([self.campaign], self.source, self.output)
        self.assertFalse(self.output.exists())


if __name__ == "__main__":
    unittest.main()
