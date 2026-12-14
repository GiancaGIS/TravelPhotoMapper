"""Offline checks for authenticated desktop basemaps and provider switching."""
import json
import unittest
from unittest.mock import call, patch
from urllib.parse import parse_qs

from PySide6.QtNetwork import QNetworkRequest
from PySide6.QtWidgets import QDialog, QLineEdit, QMainWindow

from tests.test_updates import APP, FakeManager, FakeReply
from travel_photo_mapper.services.basemap_service import BasemapService, ESRI
from travel_photo_mapper.services.map_credentials import MapCredentials
from travel_photo_mapper.ui.basemap_button import BasemapButton, KeyDialog


class Manager(FakeManager):
    def post(self, request, body):
        self.body = json.loads(body)
        return self.get(request)


class BasemapTests(unittest.TestCase):
    def setUp(self):
        self.vault = self.enterContext(patch("travel_photo_mapper.services.map_credentials.native_keyring")).return_value
        self.vault.get_password.return_value = None
        self.manager = Manager()
        self.service = BasemapService(manager=self.manager)
        self.ready = []
        self.tiles = []
        self.errors = []
        self.service.ready.connect(lambda *args: self.ready.append(args))
        self.service.tile.connect(lambda *args: self.tiles.append(args))
        self.service.failed.connect(self.errors.append)

    def test_google_session_coordinates_credits_and_image(self):
        session = FakeReply({"session": "example-session", "expiry": "4102444800"})
        credits = FakeReply({"copyright": "Map data © Test"})
        image = FakeReply(b"example", headers={"Content-Type": "image/png"})
        self.manager.replies.extend([session, credits, image])
        self.service.select("google", "test-key")
        self.assertEqual(self.manager.body["mapType"], "roadmap")
        self.assertEqual(self.manager.requests[0].url().path(), "/v1/createSession")
        self.assertFalse(self.ready)
        session.finished.emit()
        self.assertEqual(self.ready, [(1, "google", "")])
        texts = []
        self.service.credits.connect(lambda version, text: texts.append(text))
        self.service.viewport(1, 5, 48, 41, 12, 8)
        credits.finished.emit()
        self.assertEqual(texts, ["Map data © Test"])
        self.assertEqual(self.manager.requests[1].url().path(), "/tile/v1/viewport")
        self.service.request_tile(1, 10, 5, 16, 11)
        request = self.manager.requests[2]
        self.assertEqual(request.url().host(), "tile.googleapis.com")
        self.assertEqual(request.url().path(), "/v1/2dtiles/5/16/11")
        self.assertEqual(parse_qs(request.url().query()), {"session": ["example-session"], "key": ["test-key"]})
        self.assertEqual(request.attribute(QNetworkRequest.Attribute.RedirectPolicyAttribute),
                         QNetworkRequest.RedirectPolicy.ManualRedirectPolicy)
        image.finished.emit()
        self.assertEqual(self.tiles, [(1, 10, "data:image/png;base64,ZXhhbXBsZQ==")])

    def test_esri_services_use_row_before_column_and_cancel_unloaded_tiles(self):
        for style, url in ESRI.items():
            metadata = FakeReply({"copyrightText": "Test sources"})
            image = FakeReply(b"test", headers={"content-type": "image/jpeg"})
            self.manager.replies.extend([metadata, image])
            self.service.select(style, "esri-example")
            metadata.finished.emit()
            generation = self.service.generation
            self.assertEqual(self.ready[-1], (generation, style, "Test sources"))
            self.service.request_tile(generation, 1, 5, 16, 11)
            request = self.manager.requests[-1].url()
            self.assertEqual(request.toString().split("?")[0], url + "/tile/5/11/16")
            self.assertEqual(parse_qs(request.query()), {"token": ["esri-example"]})
            self.service.cancel_tile(generation, 1)
            self.assertTrue(image.aborted)
        self.assertFalse(self.tiles)
        self.assertFalse(self.errors)

    def test_switch_discards_old_session_and_invalid_tile_requests(self):
        old = FakeReply({"session": "old", "expiry": "4102444800"})
        new = FakeReply({"copyrightText": "Test"})
        self.manager.replies.extend([old, new])
        self.service.select("google", "key-one")
        self.service.select("imagery", "key-two")
        self.assertTrue(old.aborted)
        old.finished.emit()
        new.finished.emit()
        self.service.request_tile(1, 1, 5, 15, 11)
        self.service.request_tile(2, 1, 5, 32, 11)
        self.service.viewport(1, 5, 45, 40, 10, 5)
        self.assertEqual(len(self.manager.requests), 2)
        self.assertEqual(self.ready, [(2, "imagery", "Test")])
        self.assertNotIn("key-one", self.manager.requests[-1].url().toString())

    def test_auth_errors_and_malformed_replies_revert_to_osm(self):
        for reply in (FakeReply(status=403), FakeReply({"error": {"code": 498}}), FakeReply(b"invalid")):
            self.manager.replies.append(reply)
            self.service.select("streets", "test")
            reply.finished.emit()
            self.assertEqual(self.service.style, "osm")
            self.assertEqual(self.ready[-1][1:], ("osm", ""))
        self.assertEqual(self.errors, ["key", "key", "network"])

    def test_expiring_google_session_is_replaced_before_requesting_tiles(self):
        first = FakeReply({"session": "old", "expiry": "1000"})
        self.manager.replies.extend([first, FakeReply()])
        with patch("travel_photo_mapper.services.basemap_service.time.time", return_value=990):
            self.service.select("google", "test-key")
            first.finished.emit()
            self.service.request_tile(1, 1, 5, 16, 11)
        self.assertEqual(self.manager.requests[-1].url().path(), "/v1/createSession")
        self.assertNotIn("old", self.manager.requests[-1].url().toString())

    def test_dialog_cancel_key_replacement_and_removal(self):
        host = QMainWindow()
        self.addCleanup(host.close)
        button = BasemapButton(self.service, host)
        with patch.object(KeyDialog, "exec", return_value=QDialog.DialogCode.Rejected):
            button.actions_by_style["google"].trigger()
        self.assertTrue(button.actions_by_style["osm"].isChecked())
        self.assertFalse(self.manager.requests)

        def enter(dialog):
            field = dialog.fields["esri"]
            self.assertEqual(field.echoMode(), QLineEdit.EchoMode.Password)
            field.setText(next(values))
            return QDialog.DialogCode.Accepted

        values = iter(["test-key", "second-key", ""])
        self.manager.replies.extend([FakeReply(), FakeReply()])
        with patch.object(KeyDialog, "exec", enter):
            button.actions_by_style["outdoor"].trigger()
            self.assertEqual(button.style_id, "outdoor")
            button.edit_action.trigger()
            self.assertIn("second-key", self.manager.requests[-1].url().query())
            button.edit_action.trigger()
        self.assertEqual(button.style_id, "osm")
        self.assertFalse(button.keys["esri"])
        self.assertEqual(len(self.manager.requests), 2)


    def test_native_keys_are_loaded_on_demand_and_isolated_between_providers(self):
        host = QMainWindow()
        self.addCleanup(host.close)
        button = BasemapButton(self.service, host)
        button.choose("osm")
        self.vault.get_password.assert_not_called()
        self.vault.get_password.side_effect = lambda target, name: "test-" + name
        with patch.object(self.service, "select") as select, patch.object(KeyDialog, "exec") as dialog:
            button.choose("streets")
            button.choose("imagery")
            button.choose("google")
            dialog.assert_not_called()
            self.assertEqual(select.call_args_list, [call("streets", "test-esri"),
                                                     call("imagery", "test-esri"),
                                                     call("google", "test-google")])
            self.assertEqual(self.vault.get_password.call_count, 2)
            button.reset()
            self.assertFalse(button.keys)
            self.vault.delete_password.assert_not_called()

    def test_replace_then_delete_survives_restart_without_affecting_other_provider(self):
        stored = {}
        self.vault.get_password.side_effect = lambda target, name: stored.get(target)
        self.vault.set_password.side_effect = lambda target, name, value: stored.update({target: value})
        self.vault.delete_password.side_effect = lambda target, name: stored.pop(target)
        host = QMainWindow()
        self.addCleanup(host.close)
        button = BasemapButton(self.service, host)

        def enter(dialog):
            dialog.fields["google"].setText("example-g")
            dialog.fields["esri"].setText("example-e")
            return QDialog.DialogCode.Accepted

        with patch.object(KeyDialog, "exec", enter):
            button.edit_keys()
        button.reset()
        second = BasemapButton(self.service, host)

        def modify(dialog):
            self.assertEqual(dialog.fields["google"].text(), "example-g")
            self.assertEqual(dialog.fields["esri"].text(), "example-e")
            dialog.fields["google"].clear()
            dialog.fields["esri"].setText("new")
            return QDialog.DialogCode.Accepted

        with patch.object(KeyDialog, "exec", modify):
            second.edit_keys()
        second.reset()
        self.assertEqual(MapCredentials().read("google"), "")
        self.assertEqual(MapCredentials().read("esri"), "new")

    def test_locked_keyring_keeps_session_only_and_retries_unsaved_changes(self):
        host = QMainWindow()
        self.addCleanup(host.close)
        button = BasemapButton(self.service, host)
        self.vault.get_password.side_effect = RuntimeError("locked")
        self.vault.set_password.side_effect = RuntimeError("sensitive details")

        def enter(dialog):
            dialog.fields["google"].setText("example")
            return QDialog.DialogCode.Accepted

        with patch.object(KeyDialog, "exec", enter):
            button.edit_keys()
            self.assertTrue(host.statusBar().currentMessage())
            self.assertNotIn("sensitive", host.statusBar().currentMessage())
            self.assertEqual(button.keys["google"], "example")
            self.assertNotIn("esri", button.keys)
            self.vault.delete_password.assert_not_called()
            self.vault.set_password.side_effect = None
            button.edit_keys()
            self.assertEqual(self.vault.set_password.call_count, 2)
            self.assertFalse(button._unsaved)

    def test_delete_failure_is_reported_without_restoring_old_key_in_memory(self):
        host = QMainWindow()
        self.addCleanup(host.close)
        button = BasemapButton(self.service, host)
        self.vault.get_password.return_value = "previous"
        self.vault.delete_password.side_effect = RuntimeError("locked")

        def remove(dialog):
            dialog.fields["esri"].clear()
            return QDialog.DialogCode.Accepted

        with patch.object(KeyDialog, "exec", remove):
            button.edit_keys()
        self.assertEqual(button.keys["esri"], "")
        self.assertEqual(button.keys["google"], "previous")
        self.assertTrue(host.statusBar().currentMessage())
        self.vault.set_password.assert_not_called()
