import io
import os
import unittest

from PIL import Image

from helpers import OmnimicsTestCase

KO = 5   # Korean ep 2 at proofread (mei); its 2nd box was deliberately left in English
ZH = 4   # Chinese ep 2, approved


class CheckTests(OmnimicsTestCase):
    def run_checks(self, tid=KO, user="mei", measurements=None):
        return self.assertOk(self.call("post", f"/api/translations/{tid}/checks", user, json={"measurements": measurements or []}))

    def flag(self, report, code):
        return next(f for f in report["flags"] if f["check_code"] == code)

    def test_untranslated_box_is_flagged_with_evidence(self):
        f = self.flag(self.run_checks(), "untranslated")
        self.assertEqual(f["evidence"]["text"], "Fine. Just this once.")
        self.assertEqual(f["evidence"]["expected_script"], "Hangul")
        self.assertIn("box", f["evidence"])
        self.assertTrue(f["explanation"])

    def test_overflow_uses_browser_measurements(self):
        block = self.call("get", f"/api/translations/{KO}", "mei")[1]["blocks"][0]
        report = self.run_checks(measurements=[{"block_id": block["id"], "needed_px": 120, "available_px": 80, "line_px": 22}])
        f = self.flag(report, "overflow")
        self.assertEqual((f["evidence"]["needed_px"], f["evidence"]["available_px"]), (120, 80))
        # within 2px tolerance: no flag
        report = self.run_checks(measurements=[{"block_id": block["id"], "needed_px": 81, "available_px": 80}])
        self.assertEqual(self.flag(report, "overflow")["status"], "fixed")

    def test_overflow_flag_not_cleared_without_measurements(self):
        block = self.call("get", f"/api/translations/{KO}", "mei")[1]["blocks"][0]
        self.run_checks(measurements=[{"block_id": block["id"], "needed_px": 120, "available_px": 80}])
        self.assertEqual(self.flag(self.run_checks(), "overflow")["status"], "open")

    def test_submission_blocked_until_each_flag_is_decided_or_fixed(self):
        self.call("post", f"/api/translations/{KO}/advance", "mei", json={})   # proofread -> qc
        self.assertError(self.call("post", f"/api/translations/{KO}/advance", "mei", json={}), 400, "Run the automatic checks")
        report = self.run_checks()
        self.assertEqual(report["blocking"], 1)
        self.assertError(self.call("post", f"/api/translations/{KO}/advance", "mei", json={}), 400, "still needs attention")
        fid = self.flag(report, "untranslated")["id"]
        self.assertError(self.call("post", f"/api/checks/{fid}/verdict", "mei", json={"verdict": "false_alarm"}), 400, "why")
        self.assertError(self.call("post", f"/api/checks/{fid}/verdict", "demo", json={"verdict": "confirmed"}), 404, "not found")
        self.assertOk(self.call("post", f"/api/checks/{fid}/verdict", "mei", json={"verdict": "false_alarm", "note": "a loanword"}))
        self.assertEqual(self.call("post", f"/api/translations/{KO}/advance", "mei", json={})[1]["status"], "submitted")

    def test_a_dismissed_false_alarm_does_not_come_back(self):
        fid = self.flag(self.run_checks(), "untranslated")["id"]
        self.call("post", f"/api/checks/{fid}/verdict", "mei", json={"verdict": "false_alarm", "note": "ok"})
        self.assertEqual(self.flag(self.run_checks(), "untranslated")["status"], "false_alarm")

    def test_editing_text_makes_checks_stale(self):
        self.run_checks()
        t = self.call("get", f"/api/translations/{KO}", "mei")[1]
        self.call("put", f"/api/translations/{KO}/blocks", "mei", json={"blocks": t["blocks"]})
        self.assertTrue(self.call("get", f"/api/translations/{KO}/checks", "mei")[1]["stale"])

    def test_glossary_misspelling_is_flagged(self):
        t = self.call("get", f"/api/translations/{ZH}", "kai")[1]
        self.assertOk(self.call("post", "/api/series/1/glossary", "kai",
                                json={"lang": "zh", "source_term": "stone", "translation": "石头", "wrong_variants": "左边"}))
        f = self.flag(self.run_checks(ZH, "kai"), "glossary")
        self.assertEqual((f["evidence"]["found"], f["evidence"]["expected"]), ("左边", "石头"))
        self.assertError(self.call("post", "/api/series/1/glossary", "demo",
                                   json={"lang": "zh", "source_term": "a", "translation": "b"}), 403, "Only the creator")

    def test_check_that_is_wrong_too_often_is_demoted(self):
        quality = self.app.extensions["omnimics"].quality
        storage = self.app.extensions["omnimics"].storage
        with self.app.app_context():
            for i in range(10):
                storage.execute("INSERT INTO check_flags (translation_id, check_code, fingerprint, severity, message, status) "
                                "VALUES (1, 'untranslated', ?, 'error', 'x', ?)", (f"fp{i}", "false_alarm" if i < 4 else "confirmed"))
            storage.commit()
            self.assertTrue(quality.trust_table()["untranslated"]["demoted"])
        self.assertEqual(self.run_checks()["blocking"], 0)   # now only a warning

    def test_cleaning_that_changes_the_art_is_flagged_with_an_evidence_image(self):
        # a 100x100 raster page, cleaned with a scribble outside the text box
        up = self.settings.upload_dir
        Image.new("RGB", (100, 100), (200, 180, 240)).save(os.path.join(up, "orig.png"))
        cleaned = Image.new("RGB", (100, 100), (200, 180, 240))
        cleaned.paste((0, 0, 0), (70, 70, 95, 95))
        buf = io.BytesIO(); cleaned.save(buf, "PNG"); buf.seek(0)
        storage = self.app.extensions["omnimics"].storage
        with self.app.app_context():
            page = storage.query_scalar("SELECT page_id FROM translation_blocks WHERE translation_id = ? LIMIT 1", (KO,))
            storage.execute("UPDATE pages SET image_url = '/static/uploads/orig.png' WHERE id = ?", (page,))
            storage.execute("UPDATE translations SET stage = 'clean' WHERE id = ?", (KO,))
            storage.execute("UPDATE translation_tasks SET assignee_id = 3 WHERE translation_id = ? AND stage = 'clean'", (KO,))
            storage.commit()
        self.assertOk(self.call("post", f"/api/translations/{KO}/pages/{page}", "mei",
                                data={"file": (buf, "clean.png")}, content_type="multipart/form-data"))
        f = self.flag(self.run_checks(), "art_changed")
        self.assertGreater(f["evidence"]["changed_share"], 0.05)
        r = self.client.get(f["evidence"]["evidence_image"])
        self.assertEqual(r.status_code, 200)
        r.close()


class ProgressTests(OmnimicsTestCase):
    def langs(self, user=None):
        return {l["lang"]: l for l in self.call("get", "/api/series/1/translations", user)[1]["languages"]}

    def test_readers_see_stage_and_expected_date(self):
        p = self.langs()["ms"]["progress"]
        self.assertEqual((p["next_episode"], p["stage"]), (1, "review"))
        self.assertTrue(self.langs()["zh"]["progress"]["up_to_date"])
        self.assertEqual(self.langs()["ko"]["progress"]["stage_label"], "Not started")

    def test_crew_sets_schedule_and_lateness_shows(self):
        self.assertError(self.call("post", "/api/claims/3/schedule", "demo", json={"every_days": 7}), 403, "Only the crew")
        self.assertOk(self.call("post", "/api/claims/3/schedule", "kai", json={"every_days": 7}))
        p = self.langs()["ms"]["progress"]
        self.assertEqual(p["every_days"], 7)
        self.assertFalse(p["late"])
        storage = self.app.extensions["omnimics"].storage
        with self.app.app_context():
            storage.execute("UPDATE claims SET created_at = datetime('now', '-10 days') WHERE id = 3")
            storage.commit()
        self.assertTrue(self.langs()["ms"]["progress"]["late"])


if __name__ == "__main__":
    unittest.main()
