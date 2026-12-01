import hmac
import os
import secrets
import sqlite3
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path

import joblib
from flask import Flask, abort, flash, g, redirect, render_template, request, send_file, session, url_for

from accounts import add_accounts
from risk_report import VERIFICATION_STEPS, build_risk_report
from warning_signs import detect

ROOT = Path(__file__).resolve().parent
RISKS = ("Low", "Medium", "High")


def secret_key(directory):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "secret.key"
    try:
        with path.open("x") as stream:
            stream.write(secrets.token_hex(32))
    except FileExistsError:
        pass
    return path.read_text().strip()


def create_app(config=None):
    app = Flask(__name__)
    data_directory = Path(os.getenv("JOBGUARD_DATA_DIR") or app.instance_path)
    app.config.update(
        SECRET_KEY=os.getenv("JOBGUARD_SECRET"),
        BOOTSTRAP_ADMIN_PASSWORD=os.getenv("JOBGUARD_ADMIN_PASSWORD"),
        DATABASE=data_directory / "history.sqlite3",
        MODEL=ROOT / "models" / "jobguard.joblib",
        MAX_CONTENT_LENGTH=128 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SECURE=os.getenv("JOBGUARD_SECURE_COOKIES") == "1",
        SESSION_COOKIE_SAMESITE="Lax",
    )
    app.config.update(config or {})
    if not app.config["SECRET_KEY"]:
        app.config["SECRET_KEY"] = secret_key(data_directory)

    @lru_cache(maxsize=1)
    def load_model():
        return joblib.load(app.config["MODEL"])

    def database():
        if "db" not in g:
            database_path = app.config["DATABASE"]
            Path(database_path).parent.mkdir(parents=True, exist_ok=True)
            g.db = sqlite3.connect(database_path)
            g.db.row_factory = sqlite3.Row
            g.db.execute("""CREATE TABLE IF NOT EXISTS analyses (
                id INTEGER PRIMARY KEY AUTOINCREMENT, owner TEXT NOT NULL, title TEXT NOT NULL,
                company TEXT NOT NULL, advert TEXT NOT NULL, score REAL NOT NULL,
                risk TEXT NOT NULL, created TEXT NOT NULL
            )""")
            g.db.execute("""CREATE TABLE IF NOT EXISTS accounts (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT NOT NULL UNIQUE,
                password_hash TEXT NOT NULL,
                role TEXT NOT NULL DEFAULT 'member' CHECK (role IN ('member', 'admin')),
                created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            )""")
            g.db.execute("CREATE INDEX IF NOT EXISTS analyses_owner ON analyses(owner)")
        return g.db

    @app.teardown_appcontext
    def close_database(_error):
        db = g.pop("db", None)
        if db is not None:
            db.close()

    @app.before_request
    def protect_forms():
        if request.method == "POST":
            submitted = request.form.get("csrf", "")
            expected = session.get("csrf", "")
            if not expected or not hmac.compare_digest(submitted.encode(), expected.encode()):
                abort(400, "The form expired. Reopen the page and try again.")

    @app.context_processor
    def form_token():
        if "csrf" not in session:
            session["csrf"] = secrets.token_urlsafe(32)
        return {"csrf_token": session["csrf"]}

    @app.after_request
    def privacy_headers(response):
        response.headers["Cache-Control"] = "no-store"
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self'; frame-ancestors 'none'; "
            "base-uri 'none'; form-action 'self'"
        )
        asset = request.view_args.get("filename", "") if request.endpoint == "static" else ""
        if asset.startswith("vendor/ocr/"):
            response.headers["Cache-Control"] = "public, max-age=86400"
        if asset == "vendor/ocr/worker.min.js":
            response.headers["Content-Security-Policy"] += "; script-src 'self' 'wasm-unsafe-eval'"
        return response

    def fields():
        return {key: request.form.get(key, "").strip() for key in ("title", "company", "advert")}

    def validation_error(data):
        if len(data["title"]) > 120 or len(data["company"]) > 120:
            return "Use at most 120 characters for the job title and company."
        if not 20 <= len(data["advert"]) <= 12000:
            return "Enter between 20 and 12,000 characters of advertisement text."
        return None

    def assess(data):
        try:
            model = load_model()["pipeline"]
        except FileNotFoundError:
            abort(503, "The model is unavailable. Run train_model.py and try again.")
        text = " ".join((data["title"], data["advert"]))
        score = float(model.predict_proba([text])[0, 1])
        return dict(data, score=score, risk="High" if score >= .65 else "Medium" if score >= .30 else "Low")

    def render_result(result, saved):
        return render_template(
            "result.html", result=result, flags=detect(result["advert"]),
            saved=saved, verification_steps=VERIFICATION_STEPS,
        )

    def download_report(result):
        return send_file(
            build_risk_report(result, detect(result["advert"])),
            mimetype="application/pdf", as_attachment=True,
            download_name="JobGuard-AI-Risk-Assessment.pdf",
        )

    @app.get("/")
    def home():
        return render_template("home.html")

    @app.route("/checker", methods=["GET", "POST"])
    def checker():
        data = fields()
        if request.method == "GET":
            return render_template("checker.html", data=data)
        error = validation_error(data)
        if error:
            return render_template("checker.html", data=data, error=error), 422
        result = assess(data)
        return render_result(result, saved=False)

    @app.post("/checker/report")
    def report_unsaved():
        data = fields()
        error = validation_error(data)
        if error:
            abort(422, error)
        return download_report(assess(data))

    @app.post("/history/save")
    def save():
        data = fields()
        error = validation_error(data)
        if error:
            abort(422, error)
        result = assess(data)
        db = database()
        with db:
            cursor = db.execute(
                "INSERT INTO analyses (owner,title,company,advert,score,risk,created) VALUES (?,?,?,?,?,?,?)",
                (f"account:{g.user['id']}", result["title"], result["company"], result["advert"], result["score"],
                 result["risk"], datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
            )
        flash("Result saved.")
        return redirect(url_for("view_result", record_id=cursor.lastrowid), code=303)

    @app.get("/history")
    def history():
        query = request.args.get("q", "").strip()[:120]
        risk = request.args.get("risk", "")
        risk = risk if risk in RISKS else ""
        records = database().execute(
            """SELECT id,title,company,risk,created FROM analyses WHERE owner=?
            AND (?='' OR risk=?) AND (instr(lower(title),lower(?))>0 OR
            instr(lower(company),lower(?))>0 OR ?='') ORDER BY id DESC""",
            (f"account:{g.user['id']}", risk, risk, query, query, query),
        ).fetchall()
        return render_template("history.html", records=records, query=query, risk=risk, risks=RISKS)

    def find_saved_result(record_id):
        result = database().execute(
            "SELECT * FROM analyses WHERE id=? AND owner=?",
            (record_id, f"account:{g.user['id']}"),
        ).fetchone()
        if result is None:
            abort(404)
        return result

    @app.get("/history/<int:record_id>")
    def view_result(record_id):
        return render_result(find_saved_result(record_id), saved=True)

    @app.get("/history/<int:record_id>/report")
    def report_saved(record_id):
        return download_report(find_saved_result(record_id))

    @app.post("/history/<int:record_id>/delete")
    def delete(record_id):
        db = database()
        with db:
            cursor = db.execute(
                "DELETE FROM analyses WHERE id=? AND owner=?",
                (record_id, f"account:{g.user['id']}"),
            )
        if not cursor.rowcount:
            abort(404)
        flash("Result deleted.")
        return redirect(url_for("history"), code=303)

    @app.post("/history/clear")
    def clear():
        db = database()
        with db:
            db.execute("DELETE FROM analyses WHERE owner=?", (f"account:{g.user['id']}",))
        flash("History cleared.")
        return redirect(url_for("history"), code=303)

    @app.get("/model")
    def dashboard():
        try:
            report = load_model()["report"]
        except FileNotFoundError:
            abort(503, "The model dashboard becomes available after you run train_model.py.")
        return render_template("model.html", report=report)

    @app.get("/about")
    def about():
        return render_template("about.html")

    add_accounts(app, database)

    for status in (400, 403, 404, 413, 422, 503):
        app.register_error_handler(
            status, lambda error: (render_template("error.html", error=error), error.code)
        )
    return app


if __name__ == "__main__":
    create_app().run(host="127.0.0.1", port=int(os.getenv("JOBGUARD_PORT", "5000")))
