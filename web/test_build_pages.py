from base64 import b64encode
from copy import deepcopy
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from . import build_pages


class StaticReplayImagesTest(unittest.TestCase):
    def test_replays_share_png_assets_without_changing_event_visibility_or_translations(self):
        png = b"\x89PNG\r\n\x1a\n" + bytes(range(256)) * 100
        uri = "data:image/png;base64," + b64encode(png).decode()
        original = {
            "format": "match", "complete": True,
            "steps": [{"events": [{
                "msg_type": "flags_picture", "agent_name": "P01", "visible_to": ["P01"],
                "content": json.dumps({"picture": {"image": uri}, "label": "원본"}),
                "translation": {"fields": {"picture": {"image": uri}, "label": "Original"}},
            }]}] * 400,
        }
        before = deepcopy(original)
        with TemporaryDirectory() as directory:
            destination = Path(directory) / "replays"
            with patch.object(build_pages, "case_catalog", return_value=[]), \
                    patch.object(build_pages, "find_matches", return_value={"matches/example": Path("unused")}), \
                    patch.object(build_pages, "read_match", return_value=original), \
                    patch.object(build_pages, "next_match", return_value=None):
                build_pages.write_replays(destination)

            assets = list((destination / "images").glob("*.png"))
            self.assertEqual(len(assets), 1)
            self.assertEqual(assets[0].read_bytes(), png)
            for language in ("ko", "en"):
                path = destination / "matches/example" / f"{language}.json"
                self.assertLess(path.stat().st_size, 1024 * 1024)
                replay = json.loads(path.read_text())
                self.assertEqual(replay["next_match"], None)
                for step in replay["steps"]:
                    event = step["events"][0]
                    self.assertEqual(event["visible_to"], ["P01"])
                    content = json.loads(event["content"])
                    image = f"/replays/images/{assets[0].name}"
                    self.assertEqual(content, {"picture": {"image": image}, "label": "원본"})
                    self.assertEqual(event["translation"], {
                        "fields": {"picture": {"image": image}, "label": "Original"},
                    })
            self.assertEqual(original["steps"], before["steps"])

    def test_distinct_images_keep_their_bytes_and_plain_json_needs_no_assets(self):
        images = [b"\x89PNG\r\n\x1a\nfirst", b"\x89PNG\r\n\x1a\nsecond"]
        data = {"images": ["data:image/png;base64," + b64encode(image).decode() for image in images]}
        with TemporaryDirectory() as directory:
            folder = Path(directory)
            assets = folder / "images"
            assets.mkdir()
            path = folder / "replay.json"
            build_pages.write_json(path, data, images=assets)
            urls = json.loads(path.read_text())["images"]
            self.assertNotEqual(*urls)
            self.assertEqual([(assets / Path(url).name).read_bytes() for url in urls], images)
            build_pages.write_json(path, {"title": "한글", "complete": True})
            self.assertEqual(json.loads(path.read_text()), {"title": "한글", "complete": True})


if __name__ == "__main__":
    unittest.main()
