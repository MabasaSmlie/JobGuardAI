import re

import click
from flask import abort, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

USERNAME = re.compile(r"[a-z0-9][a-z0-9_.-]{2,31}")
EMAIL = re.compile(
    r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+(?:\.[a-z0-9!#$%&'*+/=?^_`{|}~-]+)*"
    r"@(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}"
)
ADMIN_LOGIN_MIN_LENGTH = 8
PROTECTED = {"checker", "save", "history", "view_result", "report_unsaved", "report_saved", "delete", "clear", "admin", "logout"}


def valid_email(email):
    return len(email) <= 254 and len(email.partition("@")[0]) <= 64 and EMAIL.fullmatch(email) is not None


def credential_error(username, password):
    if not USERNAME.fullmatch(username):
        return "Use 3 to 32 letters, numbers, dots, hyphens or underscores for your username. Start with a letter or number."
    if not 12 <= len(password) <= 128:
        return "Use a password between 12 and 128 characters."
    return None


def add_accounts(app, database):
    dummy_hash = generate_password_hash("unused-password-for-timing")

    @app.before_request
    def require_account():
        g.user = None
        if user_id := session.get("user_id"):
            g.user = database().execute(
                "SELECT id, username, role FROM accounts WHERE id=?", (user_id,)
            ).fetchone()
        if request.endpoint in PROTECTED and g.user is None:
            if request.method == "GET" and request.endpoint in {"checker", "history", "view_result"}:
                session["member_destination"] = url_for(request.endpoint, **request.view_args)
            return redirect(url_for("admin_login" if request.endpoint == "admin" else "login"), code=303)

    def sign_in(user_id):
        legacy_owner = session.get("owner")
        if legacy_owner:
            db = database()
            with db:
                db.execute(
                    "UPDATE analyses SET owner=? WHERE owner=?", (f"account:{user_id}", legacy_owner)
                )
        destination = session.get("member_destination") or url_for("checker")
        session.clear()
        session["user_id"] = user_id
        return destination

    @app.route("/register", methods=["GET", "POST"])
    def register():
        if g.user:
            return redirect(url_for("checker"))
        if request.method == "GET":
            return render_template("auth.html", registering=True)
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        error = None
        if not valid_email(email):
            error = "Enter a valid email address."
        elif not 12 <= len(password) <= 128:
            error = "Use a password between 12 and 128 characters."
        if not error and password != request.form.get("confirm", ""):
            error = "The two passwords must match."
        if error:
            return render_template("auth.html", registering=True, email=email[:254], error=error), 422
        db = database()
        with db:
            cursor = db.execute(
                "INSERT INTO accounts (username,password_hash) VALUES (?,?) ON CONFLICT(username) DO NOTHING",
                (email, generate_password_hash(password)),
            )
        if not cursor.rowcount:
            return render_template("auth.html", registering=True, email=email,
                                   error="That email address is already in use."), 409
        destination = sign_in(cursor.lastrowid)
        flash("Account created.")
        return redirect(destination, code=303)

    def authenticate(role):
        admin_sign_in = role == "admin"
        destination = "admin" if admin_sign_in else "checker"
        if g.user:
            if g.user["role"] == role:
                return redirect(url_for(destination))
            abort(403, "Sign out before signing in with a different account.")
        if request.method == "GET":
            return render_template("auth.html", admin_sign_in=admin_sign_in)
        field = "username" if admin_sign_in else "email"
        identifier = request.form.get(field, "").strip().lower()
        password = request.form.get("password", "")
        valid_identifier = USERNAME.fullmatch(identifier) if admin_sign_in else valid_email(identifier)
        min_length = ADMIN_LOGIN_MIN_LENGTH if admin_sign_in else 12
        if valid_identifier and min_length <= len(password) <= 128:
            user = verified_account(identifier, role, password)
            if user:
                member_destination = sign_in(user["id"])
                return redirect(url_for("admin") if admin_sign_in else member_destination, code=303)
        return render_template("auth.html", admin_sign_in=admin_sign_in,
                               error=f"Check your {field} and password.",
                               **{field: identifier[:32 if admin_sign_in else 254]}), 401

    def verified_account(identifier, role, password):
        user = database().execute(
            "SELECT id,password_hash FROM accounts WHERE username=? AND role=?", (identifier, role)
        ).fetchone()
        if check_password_hash(user["password_hash"] if user else dummy_hash, password):
            return user
        return None

    @app.route("/account/upgrade", methods=["GET", "POST"])
    def upgrade_account():
        if g.user:
            return redirect(url_for("checker"))
        if request.method == "GET":
            return render_template("auth.html", upgrading=True)
        username = request.form.get("username", "").strip().lower()
        email = request.form.get("email", "").strip().lower()
        password = request.form.get("password", "")
        values = {"upgrading": True, "username": username[:32], "email": email[:254]}
        if not valid_email(email):
            return render_template("auth.html", **values, error="Enter a valid email address."), 422
        user = None
        if USERNAME.fullmatch(username) and 12 <= len(password) <= 128:
            user = verified_account(username, "member", password)
        if not user:
            return render_template("auth.html", **values, error="Check your original username and password."), 401

        db = database()
        with db:
            result = db.execute(
                """UPDATE OR IGNORE accounts SET username=? WHERE id=? AND username=?""",
                (email, user["id"], username),
            )
        if not result.rowcount:
            return render_template("auth.html", **values, error="That email is already in use or the account was updated."), 409
        flash_message = "Email sign-in is now enabled for your account."
        destination = sign_in(user["id"])
        flash(flash_message)
        return redirect(destination, code=303)


    @app.route("/login", methods=["GET", "POST"])
    def login():
        return authenticate("member")

    @app.route("/admin/login", methods=["GET", "POST"])
    def admin_login():
        return authenticate("admin")


    @app.post("/logout")
    def logout():
        session.clear()
        return redirect(url_for("home"), code=303)

    @app.get("/admin")
    def admin():
        if g.user["role"] != "admin":
            abort(403, "This page is available to administrators.")
        db = database()
        totals = db.execute(
            "SELECT COUNT(*) AS total, COUNT(CASE WHEN role='admin' THEN 1 END) AS admins FROM accounts"
        ).fetchone()
        risks = db.execute(
            """SELECT analyses.risk, COUNT(*) AS total FROM analyses
               JOIN accounts ON analyses.owner = 'account:' || accounts.id
               WHERE accounts.role = 'member'
               GROUP BY analyses.risk"""
        )
        counts = {row["risk"]: row["total"] for row in risks}
        offset = max(0, min(request.args.get("offset", default=0, type=int), totals["total"]))
        users = db.execute(
            """SELECT accounts.username, accounts.role, accounts.created,
                      CASE WHEN accounts.role = 'member' THEN (
                          SELECT COUNT(*) FROM analyses
                          WHERE analyses.owner = 'account:' || accounts.id
                      ) END AS saved_adverts
               FROM accounts
               ORDER BY id DESC LIMIT 25 OFFSET ?""", (offset,)
        ).fetchall()
        return render_template("admin.html", totals=totals, counts=counts, users=users, offset=offset)

    def insert_admin(db, username, password):
        with db:
            return db.execute(
                """INSERT INTO accounts (username,password_hash,role) VALUES (?,?,'admin')
                   ON CONFLICT(username) DO NOTHING""",
                (username, generate_password_hash(password)),
            ).rowcount

    if password := app.config.get("BOOTSTRAP_ADMIN_PASSWORD"):
        username = "admin_jobguardai"
        if not ADMIN_LOGIN_MIN_LENGTH <= len(password) <= 128:
            raise ValueError("The hosted administrator password must contain 8 to 128 characters.")
        with app.app_context():
            db = database()
            account = db.execute("SELECT role, password_hash FROM accounts WHERE username=?", (username,)).fetchone()
            if not account:
                insert_admin(db, username, password)
            elif account["role"] != "admin":
                raise ValueError("The hosted administrator username is already in use.")
            elif not check_password_hash(account["password_hash"], password):
                with db:
                    db.execute(
                        "UPDATE accounts SET password_hash=? WHERE username=? AND role='admin'",
                        (generate_password_hash(password), username),
                    )


    @app.cli.command("create-admin")
    @click.option("--username", prompt=True)
    @click.password_option()
    def create_admin(username, password):
        """Create a new administrator account."""
        username = username.strip().lower()
        if error := credential_error(username, password):
            raise click.ClickException(error)
        if not insert_admin(database(), username, password):
            raise click.ClickException("That username is already in use. Choose a new username.")
        click.echo(f"Administrator created for {username}.")
