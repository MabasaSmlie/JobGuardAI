import re
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path

import joblib

from app import create_app
from train_model import ARTIFACT
from warning_signs import detect

ADVERT = (
    "Apply immediately and pay a registration fee. Send your passport and email "
    "recruiter@gmail.com. We offer $350 per hour. <script>alert(1)</script>"
)


class JobGuardTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        model = ARTIFACT
        self.assertTrue(model.is_file(), "Train with train_model.py before running tests")
        self.app = create_app({
            "TESTING": True, "SECRET_KEY": "testing-only",
            "DATABASE": Path(directory.name) / "test.sqlite3",
        })
        self.client = self.app.test_client()
        self.password = "campus-test-password"
        self.assertEqual(self.auth(self.client, "/register", "member-one@example.com").status_code, 303)

    def auth(self, client, route, identifier, **overrides):
        response = client.get(route)
        token = re.search(rb'name="csrf" value="([^"]+)"', response.data)[1].decode()
        field = "username" if route == "/admin/login" else "email"
        data = {field: identifier, "password": self.password, "confirm": self.password, "csrf": token}
        return client.post(route, data=data | overrides)

    def form(self, client=None, **overrides):
        client = client or self.client
        response = client.get("/checker")
        token = re.search(rb'name="csrf" value="([^"]+)"', response.data)[1].decode()
        return dict(title="Support Analyst", company="Campus Demo", advert=ADVERT, csrf=token) | overrides

    def save(self, **overrides):
        response = self.client.post("/history/save", data=self.form(**overrides))
        self.assertEqual(response.status_code, 303)
        return response.headers["Location"]

    def test_pages_and_real_metrics(self):
        for route in ("/", "/checker", "/history", "/model", "/about", "/static/css/app.css", "/static/js/app.js"):
            with self.subTest(route=route):
                response = self.client.get(route)
                self.addCleanup(response.close)
                self.assertEqual(response.status_code, 200)
        report = joblib.load(ARTIFACT)["report"]
        self.assertEqual(report["legitimate"] + report["fraudulent"], report["source_rows"])
        self.assertEqual(sum(map(sum, report["matrix"])), report["test_rows"])
        for value in report["metrics"].values():
            self.assertIn(f"{value:.3f}".encode(), self.client.get("/model").data)

    def test_ocr_worker_only_allows_webassembly_on_its_own_response(self):
        checker = self.client.get("/checker")
        self.assertIn(b'Add text from a screenshot', checker.data)
        self.assertNotIn("wasm-unsafe-eval", checker.headers["Content-Security-Policy"])
        with self.client.get("/static/vendor/ocr/worker.min.js") as worker:
            self.assertEqual(worker.status_code, 200)
            self.assertIn("'wasm-unsafe-eval'", worker.headers["Content-Security-Policy"])
            self.assertIn("public", worker.headers["Cache-Control"])

    def test_prediction_flags_escaping_and_opt_in(self):
        form = self.form()
        response = self.client.post("/checker", data=form)
        self.assertEqual(response.status_code, 200)
        pipeline = joblib.load(ARTIFACT)["pipeline"]
        score = pipeline.predict_proba([f"{form['title']} {ADVERT}"])[0, 1]
        self.assertIn(f"{score * 100:.1f}%".encode(), response.data)
        self.assertIn(b"Upfront payment", response.data)
        self.assertIn(b"&lt;script&gt;", response.data)
        self.assertNotIn(b"<script>alert(1)</script>", response.data)
        self.assertIn(b"No saved analyses yet.", self.client.get("/history").data)
        self.assertEqual(len(detect(ADVERT)), 6)

    def test_download_pdf_for_unsaved_and_owned_saved_results(self):
        form = self.form(title="Sales <Associate> & Support")
        result = self.client.post("/checker", data=form)
        self.assertIn(b'formaction="/checker/report"', result.data)
        self.assertEqual(self.client.post("/checker/report", data={"advert": ADVERT}).status_code, 400)
        self.assertEqual(self.client.post("/checker/report", data=self.form(advert="short")).status_code, 422)
        with self.client.post("/checker/report", data=form) as download:
            self.assertEqual(download.status_code, 200)
            self.assertEqual(download.mimetype, "application/pdf")
            self.assertIn("attachment; filename=JobGuard-AI-Risk-Assessment.pdf",
                          download.headers["Content-Disposition"])
            self.assertEqual(download.headers["Cache-Control"], "no-store")
            self.assertTrue(download.data.startswith(b"%PDF-"))
        self.assertIn(b"No saved analyses yet.", self.client.get("/history").data)

        path = self.save()
        self.assertIn(f'href="{path}/report"'.encode(), self.client.get(path).data)
        with self.client.get(path + "/report") as download:
            self.assertEqual(download.status_code, 200)
            self.assertTrue(download.data.startswith(b"%PDF-"))
        self.assertEqual(self.app.test_client().get(path + "/report").headers["Location"], "/login")
        other = self.app.test_client()
        self.assertEqual(self.auth(other, "/register", "other-pdf@example.com").status_code, 303)
        self.assertEqual(other.get(path + "/report").status_code, 404)

    def test_saved_history_search_filter_delete_and_clear(self):
        first = self.save()
        second = self.save(title="Designer", company="Studio")
        self.assertIn(b"Support Analyst", self.client.get(first).data)
        other = self.app.test_client()
        self.assertEqual(self.auth(other, "/register", "another-member@example.com").status_code, 303)
        self.assertEqual(other.get(first).status_code, 404)
        self.assertEqual(other.post(first + "/delete", data=self.form(other)).status_code, 404)
        self.assertNotIn(b"Designer", self.client.get("/history?q=campus").data)
        self.assertIn(b"Campus Demo", self.client.get("/history?q=campus").data)
        self.assertIn(b"No results match", self.client.get("/history?q=%27+OR+1%3D1").data)
        score = joblib.load(ARTIFACT)["pipeline"].predict_proba([f"Support Analyst {ADVERT}"])[0, 1]
        risk = "High" if score >= .65 else "Medium" if score >= .30 else "Low"
        self.assertIn(b"Support Analyst", self.client.get(f"/history?risk={risk}").data)
        token = {"csrf": self.form()["csrf"]}
        self.assertEqual(self.client.post(first + "/delete", data=token).status_code, 303)
        self.assertEqual(self.client.get(first).status_code, 404)
        self.assertIn(b"Delete all saved analyses", self.client.get("/history").data)
        self.assertEqual(self.client.post("/history/clear", data=token).status_code, 303)
        self.assertEqual(self.client.get(second).status_code, 404)

    def test_hosted_bootstrap_creates_the_database_directory(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        path = Path(directory.name) / "instance" / "history.sqlite3"
        hosted = create_app({"SECRET_KEY": "hosted-test", "DATABASE": path,
                             "BOOTSTRAP_ADMIN_PASSWORD": self.password})
        self.assertTrue(path.is_file())
        admin = hosted.test_client()
        self.assertEqual(self.auth(admin, "/admin/login", "admin_jobguardai").headers["Location"], "/admin")
        self.assertEqual(admin.get("/admin").status_code, 200)
        replacement = "rotated-8"
        rotated = create_app({"SECRET_KEY": "hosted-test", "DATABASE": path,
                              "BOOTSTRAP_ADMIN_PASSWORD": replacement}).test_client()
        self.assertEqual(self.auth(rotated, "/admin/login", "admin_jobguardai").status_code, 401)
        self.assertEqual(self.auth(rotated, "/admin/login", "ADMIN_JOBGUARDAI",
                                   password=replacement).headers["Location"], "/admin")

    def test_home_checker_entry_and_member_destination(self):
        visitor = self.app.test_client()
        self.assertIn(b'href="/checker">Check Job Advert', visitor.get("/").data)
        response = visitor.get("/checker", follow_redirects=True)
        self.assertIn(b"continue to the advert checker", response.data)
        self.assertEqual(self.auth(visitor, "/register", "checker-visitor@example.com").headers["Location"], "/checker")
        self.assertEqual(visitor.post("/checker", data=self.form(visitor)).status_code, 200)

        returning = self.app.test_client()
        self.assertEqual(returning.get("/history").headers["Location"], "/login")
        self.assertEqual(self.auth(returning, "/login", "checker-visitor@example.com").headers["Location"], "/history")

    def test_registration_and_admin_permissions(self):
        visitor = self.app.test_client()
        for route in ("/checker", "/history"):
            self.assertEqual(visitor.get(route).headers["Location"], "/login")
        self.assertEqual(visitor.get("/admin").headers["Location"], "/admin/login")
        self.assertIn(b"User sign in", visitor.get("/login").data)
        self.assertIn(b"Admin sign in", visitor.get("/admin/login").data)
        self.assertEqual(self.auth(visitor, "/admin/login", "member-one@example.com").status_code, 401)
        self.assertEqual(self.client.get("/admin").status_code, 403)
        self.assertEqual(self.auth(visitor, "/register", "MEMBER-ONE@EXAMPLE.COM").status_code, 409)
        self.assertEqual(self.auth(visitor, "/register", "bad account").status_code, 422)
        self.assertEqual(self.auth(visitor, "/register", "member-two@example.com", confirm="mismatch").status_code, 422)
        self.assertEqual(self.auth(visitor, "/login", "member-one@example.com", password="wrong-long-password").status_code, 401)
        self.assertEqual(self.auth(visitor, "/register", "member-two@example.com", role="admin").status_code, 303)
        self.assertEqual(visitor.get("/admin").status_code, 403)
        result = self.app.test_cli_runner().invoke(
            args=["create-admin", "--username", "site-admin", "--password", self.password]
        )
        self.assertEqual(result.exit_code, 0, result.output)
        admin = self.app.test_client()
        self.assertEqual(self.auth(admin, "/login", "site-admin").status_code, 401)
        self.assertEqual(self.auth(admin, "/admin/login", "site-admin").headers["Location"], "/admin")
        self.save(company="Private Company Name")
        dashboard = admin.get("/admin")
        self.assertEqual(dashboard.status_code, 200)
        self.assertIn(b"member-one@example.com", dashboard.data)
        self.assertIn(b"Saved analyses by risk", dashboard.data)
        self.assertNotIn(b"Private Company Name", dashboard.data)

    def test_admin_counts_only_currently_saved_member_adverts(self):
        other = self.app.test_client()
        self.assertEqual(self.auth(other, "/register", "second-member@example.com").status_code, 303)
        self.assertEqual(other.post("/checker", data=self.form(other)).status_code, 200)

        first = self.save(title="First saved advert")
        self.save(title="Second saved advert")
        result = self.app.test_cli_runner().invoke(
            args=["create-admin", "--username", "activity-admin", "--password", self.password]
        )
        self.assertEqual(result.exit_code, 0, result.output)
        admin = self.app.test_client()
        self.assertEqual(self.auth(admin, "/admin/login", "activity-admin").status_code, 303)
        self.assertEqual(admin.post("/history/save", data=self.form(admin)).status_code, 303)

        def saved_count(contents, account):
            row = next(row for row in contents.split("</tr>") if account + "</span></th>" in row)
            return re.search(r'<td class="admin-saved-count">(.*?)</td>', row)[1]

        overview = admin.get("/admin").text
        self.assertIn("<dt>Member saved adverts</dt><dd>2</dd>", overview)
        self.assertEqual(saved_count(overview, "member-one@example.com"), "2")
        self.assertEqual(saved_count(overview, "second-member@example.com"), "0")
        self.assertIn("Not applicable", saved_count(overview, "activity-admin"))
        self.assertNotIn("First saved advert", overview)

        self.assertEqual(self.client.post(first + "/delete", data=self.form()).status_code, 303)
        overview = admin.get("/admin").text
        self.assertEqual(saved_count(overview, "member-one@example.com"), "1")
        self.assertIn("<dt>Member saved adverts</dt><dd>1</dd>", overview)

    def test_history_persists_after_signing_in_again(self):
        path = self.save()
        self.assertEqual(self.client.post("/logout", data=self.form()).status_code, 303)
        self.assertEqual(self.client.get(path).headers["Location"], "/login")
        new_browser = self.app.test_client()
        self.assertEqual(self.auth(new_browser, "/login", "MEMBER-ONE@example.com").status_code, 303)
        self.assertEqual(new_browser.get(path).status_code, 200)

    def test_existing_member_can_switch_to_email_and_keep_history(self):
        path = self.save()
        with closing(sqlite3.connect(self.app.config["DATABASE"])) as db, db:
            db.execute("UPDATE accounts SET username=? WHERE username=?", ("old-member", "member-one@example.com"))
        visitor = self.app.test_client()
        self.assertEqual(self.auth(visitor, "/login", "old-member").status_code, 401)
        def upgrade(**overrides):
            return self.auth(visitor, "/account/upgrade", "new-member@example.com",
                             **({"username": "old-member"} | overrides))
        self.assertEqual(upgrade(password="incorrect-password").status_code, 401)
        self.assertEqual(upgrade().status_code, 303)
        self.assertEqual(visitor.get(path).status_code, 200)
        returning = self.app.test_client()
        self.assertEqual(self.auth(returning, "/login", "NEW-MEMBER@example.com").status_code, 303)
        self.assertEqual(returning.get(path).status_code, 200)

    def test_legacy_history_transfers_from_the_original_browser(self):
        legacy_browser = self.app.test_client()
        with legacy_browser.session_transaction() as state:
            state["owner"] = "old-browser-token"
        with closing(sqlite3.connect(self.app.config["DATABASE"])) as db, db:
            row = db.execute(
                """INSERT INTO analyses (owner,title,company,advert,score,risk,created)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                ("old-browser-token", "Legacy advert", "", ADVERT, .2, "Low", "2026-11-30"),
            )
            path = f"/history/{row.lastrowid}"
        self.assertEqual(self.client.get(path).status_code, 404)
        self.assertEqual(self.auth(legacy_browser, "/register", "returning-user@example.com").status_code, 303)
        self.assertIn(b"Legacy advert", legacy_browser.get(path).data)
        self.assertEqual(self.client.get(path).status_code, 404)

    def test_invalid_inputs_and_csrf(self):
        self.assertEqual(self.client.post("/checker", data={"advert": ADVERT}).status_code, 400)
        self.assertEqual(self.client.post("/checker", data=self.form(advert="too short")).status_code, 422)
        self.assertEqual(self.client.post("/history/save", data=self.form(title="x" * 121)).status_code, 422)
        self.assertEqual(self.client.post("/history/clear").status_code, 400)
        self.assertEqual(self.client.post("/checker", data={"advert": "x" * 140000}).status_code, 413)


if __name__ == "__main__":
    unittest.main()
