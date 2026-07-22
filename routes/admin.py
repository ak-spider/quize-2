import io
from functools import wraps

import pandas as pd
from flask import Blueprint, render_template, request, redirect, url_for, session, flash

from models.question import Question
from models.result import Result
from models.quiz_status import QuizStatus
from models.team import Team
from models.violation import Violation
from models.admin import Admin
from models.login_validation import LoginValidationSettings, ValidTeam, DuplicateLoginName

admin_bp = Blueprint("admin", __name__)

REQUIRED_UPLOAD_COLUMNS = {
    "round_number", "text", "option_a", "option_b", "option_c", "option_d", "correct_option",
}

REQUIRED_LOGIN_COLUMNS = {"team_name", "login_name"}


def _db():
    from app import get_db
    return get_db()


def _emit_status_change():
    from app import socketio
    socketio.emit("quiz_status_changed", {}, namespace="/")


def admin_required(f):
    @wraps(f)
    def wrapper(*a, **kw):
        if not session.get("is_admin"):
            return redirect(url_for("admin.login"))
        return f(*a, **kw)
    return wrapper


@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u = request.form.get("username", "").strip()
        p = request.form.get("password", "").strip()
        if Admin.check(_db(), u, p):
            session["is_admin"] = True
            session["admin_user"] = u
            return redirect(url_for("admin.dashboard"))
        flash("Invalid admin credentials.", "error")
    return render_template("admin/login.html")


@admin_bp.route("/logout")
def logout():
    session.pop("is_admin", None)
    session.pop("admin_user", None)
    return redirect(url_for("admin.login"))


@admin_bp.route("/", methods=["GET", "POST"])
@admin_required
def dashboard():
    db = _db()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "toggle_active":
            team_id = request.form["team_id"]
            active = request.form.get("active") == "1"
            Team.set_active(db, team_id, active)
            flash("Team enabled." if active else "Team disabled.", "success")
        elif action == "delete_team":
            team_id = request.form["team_id"]
            Team.delete(db, team_id)
            flash("Team deleted.", "success")
        elif action == "delete_all_teams":
            Team.delete_all(db)
            Result.reset_all(db)
            flash("All registered teams, results, and violations cleared.", "success")
        return redirect(url_for("admin.dashboard"))
    return render_template(
        "admin/dashboard.html",
        teams=Team.all(db),
        questions_count=len(Question.all(db)),
        rounds=Question.rounds(db),
    )


@admin_bp.route("/login-validation", methods=["GET", "POST"])
@admin_required
def login_validation():
    db = _db()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "toggle":
            enabled = request.form.get("enabled") == "1"
            LoginValidationSettings.set_enabled(db, enabled)
            flash("Login Data Validation enabled." if enabled else "Login Data Validation disabled.", "success")
        elif action == "create":
            team_name = request.form.get("team_name", "").strip()
            login_name = request.form.get("login_name", "").strip()
            team_members = request.form.get("team_members", "").strip()
            if not team_name or not login_name:
                flash("Team Name and Login Name are required.", "error")
            else:
                try:
                    ValidTeam.create(db, team_name, login_name, team_members)
                    flash("Team added.", "success")
                except DuplicateLoginName:
                    flash("A team with that Login Name already exists.", "error")
        elif action == "update":
            valid_team_id = request.form["id"]
            team_name = request.form.get("team_name", "").strip()
            login_name = request.form.get("login_name", "").strip()
            team_members = request.form.get("team_members", "").strip()
            if not team_name or not login_name:
                flash("Team Name and Login Name are required.", "error")
            else:
                try:
                    ValidTeam.update(db, valid_team_id, team_name, login_name, team_members)
                    flash("Team updated.", "success")
                except DuplicateLoginName:
                    flash("A team with that Login Name already exists.", "error")
        elif action == "delete":
            ValidTeam.delete(db, request.form["id"])
            flash("Team removed.", "success")
        elif action == "upload":
            file = request.files.get("login_data_file")
            if not file or not file.filename:
                flash("Choose a CSV or Excel file first.", "error")
                return redirect(url_for("admin.login_validation"))
            try:
                rows = _parse_login_data_file(file)
                added = skipped = 0
                for row in rows:
                    try:
                        ValidTeam.create(db, row["team_name"], row["login_name"], row["team_members"])
                        added += 1
                    except DuplicateLoginName:
                        skipped += 1
                msg = f"Imported {added} team(s) from {file.filename}."
                if skipped:
                    msg += f" {skipped} skipped (duplicate login name)."
                flash(msg, "success")
            except ValueError as e:
                flash(str(e), "error")
            except Exception as e:
                flash(f"Could not read file: {e}", "error")
        return redirect(url_for("admin.login_validation"))

    edit_id = request.args.get("edit")
    edit_team = ValidTeam.get(db, edit_id) if edit_id else None
    return render_template(
        "admin/login_validation.html",
        settings=LoginValidationSettings.get(db),
        valid_teams=ValidTeam.all(db),
        edit_team=edit_team,
    )


@admin_bp.route("/round", methods=["GET", "POST"])
@admin_required
def round_control():
    db = _db()
    if request.method == "POST":
        action = request.form.get("action")
        if action == "open":
            QuizStatus.open_round(db)
        elif action == "close":
            QuizStatus.close_round(db)
        elif action == "next":
            QuizStatus.next_round(db)
        elif action == "goto_round":
            try:
                QuizStatus.goto_round(db, int(request.form.get("round_number", 1)))
                flash(f"Round {request.form.get('round_number')} opened.", "success")
            except (TypeError, ValueError):
                flash("Invalid round number.", "error")
        elif action == "finish":
            QuizStatus.finish(db)
        elif action == "reset":
            QuizStatus.reset(db)
            Result.reset_all(db)
        elif action == "duration":
            try:
                QuizStatus.set_duration(db, int(request.form.get("duration", 60)))
            except ValueError:
                flash("Invalid duration.", "error")
        elif action == "set_schedule":
            value = request.form.get("start_datetime", "").strip()
            if value and QuizStatus.parse_start(value) is None:
                flash("Invalid start date/time.", "error")
            else:
                QuizStatus.set_schedule(db, value)
                flash("Quiz start time scheduled." if value else "Schedule cleared.", "success")
        elif action == "clear_schedule":
            QuizStatus.clear_schedule(db)
            flash("Schedule cleared.", "success")
        elif action == "toggle_auto_advance":
            QuizStatus.set_auto_advance(db, request.form.get("enabled") == "1")
            flash(
                "Auto-advance enabled." if request.form.get("enabled") == "1" else "Auto-advance disabled.",
                "success",
            )
        _emit_status_change()
        return redirect(url_for("admin.round_control"))

    status = QuizStatus.get(db)
    return render_template(
        "admin/round_control.html",
        rounds=Question.rounds(db),
        schedule_status=QuizStatus.schedule_label(status),
        submitted_count=Result.submitted_count(db, status["current_round"]),
        team_count=Team.active_count(db),
        opened_rounds=QuizStatus.get_opened_rounds(status),
        current_round=status["current_round"],
    )


def _parse_question_file(file_storage):
    """Reads an uploaded .csv / .xlsx / .xls question file into a list of
    row dicts. Expected columns (case-insensitive, order doesn't matter):
    round_number, text, option_a, option_b, option_c, option_d, correct_option."""
    filename = (file_storage.filename or "").lower()
    raw = file_storage.read()

    if filename.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(raw))
    elif filename.endswith(".xlsx"):
        df = pd.read_excel(io.BytesIO(raw), engine="openpyxl")
    elif filename.endswith(".xls"):
        df = pd.read_excel(io.BytesIO(raw), engine="xlrd")
    else:
        raise ValueError("Unsupported file type. Upload a .csv, .xlsx, or .xls file.")

    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = REQUIRED_UPLOAD_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"Missing required column(s): {', '.join(sorted(missing))}")

    rows = []
    for i, r in df.iterrows():
        try:
            round_number = int(r["round_number"])
        except (TypeError, ValueError):
            raise ValueError(f"Row {i + 2}: round_number must be a number.")
        text = str(r["text"]).strip()
        a, b, c, d = (str(r["option_a"]).strip(), str(r["option_b"]).strip(),
                      str(r["option_c"]).strip(), str(r["option_d"]).strip())
        correct = str(r["correct_option"]).strip().upper()
        if not text or text.lower() == "nan":
            raise ValueError(f"Row {i + 2}: question text is empty.")
        if correct not in ("A", "B", "C", "D"):
            raise ValueError(f"Row {i + 2}: correct_option must be A, B, C, or D (got '{correct}').")
        rows.append({
            "round_number": round_number, "text": text,
            "option_a": a, "option_b": b, "option_c": c, "option_d": d,
            "correct_option": correct,
        })
    return rows


def _parse_login_data_file(file_storage):
    """Reads an uploaded .csv / .xlsx / .xls login-data file into a list of
    row dicts. Required columns: team_name, login_name.
    Optional column: team_members."""
    filename = (file_storage.filename or "").lower()
    raw = file_storage.read()

    if filename.endswith(".csv"):
        df = pd.read_csv(io.BytesIO(raw))
    elif filename.endswith(".xlsx"):
        df = pd.read_excel(io.BytesIO(raw), engine="openpyxl")
    elif filename.endswith(".xls"):
        df = pd.read_excel(io.BytesIO(raw), engine="xlrd")
    else:
        raise ValueError("Unsupported file type. Upload a .csv, .xlsx, or .xls file.")

    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = REQUIRED_LOGIN_COLUMNS - set(df.columns)
    if missing:
        raise ValueError(f"Missing required column(s): {', '.join(sorted(missing))}")

    rows = []
    for i, r in df.iterrows():
        team_name = str(r["team_name"]).strip()
        login_name = str(r["login_name"]).strip()
        team_members = str(r.get("team_members", "") or "").strip()
        if team_members.lower() == "nan":
            team_members = ""
        if not team_name or team_name.lower() == "nan":
            raise ValueError(f"Row {i + 2}: team_name is empty.")
        if not login_name or login_name.lower() == "nan":
            raise ValueError(f"Row {i + 2}: login_name is empty.")
        rows.append({"team_name": team_name, "login_name": login_name, "team_members": team_members})
    return rows


@admin_bp.route("/questions", methods=["GET", "POST"])
@admin_required
def questions():
    db = _db()
    if request.method == "POST":
        action = request.form.get("action", "create")
        if action == "delete":
            Question.delete(db, request.form["id"])
        elif action == "upload":
            file = request.files.get("question_file")
            if not file or not file.filename:
                flash("Choose a CSV or Excel file first.", "error")
                return redirect(url_for("admin.questions"))
            try:
                rows = _parse_question_file(file)
                count = Question.bulk_create(db, rows)
                flash(f"Imported {count} question(s) from {file.filename}.", "success")
            except ValueError as e:
                flash(str(e), "error")
            except Exception as e:
                flash(f"Could not read file: {e}", "error")
        else:
            Question.create(
                db,
                int(request.form["round_number"]),
                request.form["text"].strip(),
                request.form["option_a"].strip(),
                request.form["option_b"].strip(),
                request.form["option_c"].strip(),
                request.form["option_d"].strip(),
                request.form["correct_option"].strip().upper(),
            )
        return redirect(url_for("admin.questions"))
    return render_template("admin/questions.html", questions=Question.all(db))


@admin_bp.route("/leaderboard")
@admin_required
def leaderboard():
    return render_template("admin/leaderboard.html", leaderboard=Result.leaderboard(_db()))


@admin_bp.route("/results")
@admin_required
def results():
    db = _db()
    data = {}
    for r in Question.rounds(db):
        data[r] = Result.round_results(db, r)
    return render_template("admin/results.html", data=data)


@admin_bp.route("/winner")
@admin_required
def winner():
    board = Result.leaderboard(_db())
    winner = board[0] if board else None
    return render_template("admin/winner.html", winner=winner, leaderboard=board)


@admin_bp.route("/violations")
@admin_required
def violations():
    return render_template("admin/violations.html", rows=Violation.recent(_db(), limit=200))


@admin_bp.route("/history", methods=["GET", "POST"])
@admin_required
def history():
    db = _db()
    if request.method == "POST":
        act = request.form.get("action")
        if act == "clear":
            Result.clear_all(db)
        elif request.form.get("id"):
            Result.delete(db, request.form.get("id"))
        return redirect(url_for("admin.history"))
    rows = Result.all_rows_desc(db)
    return render_template("admin/history.html", rows=rows)
