import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import desktop_bridge  # noqa: E402
from desktop_bridge import (  # noqa: E402
    BridgeError, ConnectionLost, Desktop, Watcher, apply_changes, opened_report, read_message, write_message)


class FakeDesktop:
    pid = 7

    def __init__(self):
        self.unsaved = False
        self.reloads = []

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass

    def state(self, timeout=0):
        return {"hasUnsavedChanges": self.unsaved}

    def reload(self, model=False):
        self.reloads.append(model)


class FakePipe:
    """Answers each request with the next prepared answer."""

    def __init__(self, *answers):
        self.answers = list(answers)
        self.requests = []
        self.output = io.BytesIO()

    def write(self, data):
        request = read_message(io.BytesIO(data))
        self.requests.append(request)
        self.output = io.BytesIO()
        write_message(self.output, {"jsonrpc": "2.0", "method": "notice", "params": {}})
        write_message(self.output, {"jsonrpc": "2.0", "id": request["id"], **self.answers.pop(0)})
        self.output.seek(0)

    def read(self, size):
        return self.output.read(min(size, 5))  # pipes may return less than asked


class ProtocolTest(unittest.TestCase):
    def test_text_survives(self):
        stream = io.BytesIO()
        write_message(stream, {"path": "Báo cáo"})
        stream.seek(0)
        self.assertEqual(read_message(stream), {"path": "Báo cáo"})

    def test_call_skips_other_messages(self):
        pipe = FakePipe({"result": {"hasUnsavedChanges": True}})
        self.assertEqual(Desktop(1, pipe).state(), {"hasUnsavedChanges": True})
        self.assertEqual(pipe.requests[0]["method"], desktop_bridge.STATE)

    def test_retries_only_when_told_to(self):
        busy = {"error": {"code": 1, "message": "busy", "data": {"retryable": True, "retryAfterMs": 1}}}
        pipe = FakePipe(busy, {"result": {"success": True}})
        Desktop(1, pipe).reload(model=True)
        self.assertEqual(pipe.requests[1]["params"]["args"], {"reloadModelDefinition": True})
        with self.assertRaisesRegex(BridgeError, "bad"):
            Desktop(1, FakePipe({"error": {"code": 1, "message": "bad"}})).state()

    def test_rejected_reload_and_lost_connection(self):
        with self.assertRaises(BridgeError):
            Desktop(1, FakePipe({"result": {"success": False}})).reload()
        with self.assertRaises(ConnectionLost):
            read_message(io.BytesIO(b"Content-Length: 5\r\n\r\n{"))


class ProjectTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.report, self.model = self.root / "A.Report", self.root / "A.SemanticModel"
        (self.report / ".pbi").mkdir(parents=True)
        self.model.mkdir()
        self.desktop = FakeDesktop()
        self.logs = []

    def watcher(self, **options):
        return Watcher(self.desktop, self.report, self.model, log=self.logs.append, **options)

    def test_refresh_only_after_a_model_reload(self):
        with patch.object(desktop_bridge, "connect", return_value=self.desktop), \
                patch.object(desktop_bridge, "press_refresh", return_value="done") as press:
            apply_changes(self.report, refresh_button="Refresh now")
            apply_changes(self.report, model=True)
            press.assert_not_called()
            self.assertEqual(apply_changes(self.report, model=True)[0], True)
            press.assert_not_called()
            applied, message = apply_changes(self.report, model=True, refresh_button="Refresh now")
            self.assertTrue(applied)
            self.assertIn("Ctrl+S", message)
            press.return_value = "timeout"
            self.assertFalse(apply_changes(self.report, model=True, refresh_button="Refresh now")[0])
            press.return_value = "none"
            self.assertEqual(desktop_bridge.refresh_now(7), (True, ""))
            press.side_effect = BridgeError("x")
            self.assertFalse(desktop_bridge.refresh_now(7)[0])

    def test_opened_report(self):
        project = self.root / "Other name.pbip"
        project.write_text(json.dumps({"artifacts": [{"report": {"path": "A.Report"}}]}), encoding="utf-8")
        self.assertEqual(opened_report(str(project)), self.report)
        self.assertEqual(opened_report(str(self.report / "definition.pbir")), self.report)
        self.assertIsNone(opened_report(str(self.root / "A.pbix")))
        self.assertIsNone(opened_report(""))

    def test_apply_changes_keeps_unsaved_work(self):
        with patch.object(desktop_bridge, "connect", return_value=self.desktop):
            self.assertTrue(apply_changes(self.report)[0])
            self.desktop.unsaved = True
            self.assertFalse(apply_changes(self.report)[0])
            self.assertEqual(self.desktop.reloads, [False])
            self.assertTrue(apply_changes(self.report, model=True, discard_unsaved=True)[0])
        self.assertEqual(self.desktop.reloads, [False, True])

    def test_apply_changes_without_an_open_report(self):
        with patch.object(desktop_bridge, "desktop_pids", return_value=[]):
            applied, message = apply_changes(self.report)
        self.assertFalse(applied)
        self.assertIn("chưa mở", message)

    def test_one_reload_after_files_settle(self):
        w = self.watcher()
        self.assertEqual(w.tick(), "idle")
        (self.report / "visual.json").write_text("{}")
        self.assertEqual([w.tick() for _ in range(3)], ["settling", "reloaded", "idle"])
        (self.model / "TableA.tmdl").write_text("table TableA")
        self.assertEqual([w.tick() for _ in range(3)], ["settling", "reloaded", "idle"])
        self.assertEqual(self.desktop.reloads, [False, True])

    def test_ignores_desktop_cache(self):
        w = self.watcher()
        (self.report / ".pbi" / "localSettings.json").write_text("{}")
        self.assertEqual(w.tick(), "idle")

    def test_waits_for_valid_json(self):
        w = self.watcher()
        (self.report / "visual.json").write_text("{")
        self.assertEqual([w.tick() for _ in range(2)], ["settling", "invalid-json"])
        (self.report / "visual.json").write_text("{  }")
        self.assertEqual([w.tick() for _ in range(2)], ["settling", "reloaded"])

    def test_watcher_keeps_unsaved_work(self):
        self.desktop.unsaved = True
        w = self.watcher()
        (self.report / "visual.json").write_text("{}")
        self.assertEqual([w.tick() for _ in range(3)], ["settling", "unsaved", "unsaved"])
        self.assertEqual(len(self.logs), 1)
        self.desktop.unsaved = False  # saved in Desktop, which wrote the files itself
        self.assertEqual([w.tick() for _ in range(2)], ["saved-in-desktop", "idle"])
        self.assertEqual(self.desktop.reloads, [])

        forced = self.watcher(discard_unsaved=True)
        self.desktop.unsaved = True
        (self.report / "visual.json").write_text("{    }")
        self.assertEqual([forced.tick() for _ in range(2)], ["settling", "reloaded"])


if __name__ == "__main__":
    unittest.main()
