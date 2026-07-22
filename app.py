import os
from flask import Flask, g
from flask_socketio import SocketIO

from routes.auth import auth_bp
from routes.quiz import quiz_bp
from routes.admin import admin_bp
from firestore_db import get_firestore

socketio = SocketIO(cors_allowed_origins="*", async_mode="gevent")


def get_db():
    """Returns the Firestore client. Cached per-request in flask.g so the
    same handle is reused across models within one request, mirroring how
    the old sqlite3 connection was cached."""
    if "db" not in g:
        g.db = get_firestore()
    return g.db


def close_db(_e=None):
    g.pop("db", None)


def seed_defaults():
    """Populate baseline documents on first run: a default admin account,
    the quiz_status singleton, and a handful of sample questions -- mirrors
    what database/quiz.sql used to INSERT for a fresh SQLite database.
    Every write here is idempotent, so it's safe to call on every boot."""
    from models.admin import Admin
    from models.quiz_status import QuizStatus
    from models.question import Question

    db = get_firestore()

    Admin.ensure_seed(db, "akash", "akash2004")

    QuizStatus.get(db)  # creates the quiz_status/status doc with defaults if missing

    if not Question.all(db):
        Question.bulk_create(db, [
            {"round_number": 1, "text": "Capital of France?", "option_a": "Berlin", "option_b": "Paris", "option_c": "Rome", "option_d": "Madrid", "correct_option": "B"},
            {"round_number": 1, "text": "Largest planet in our solar system?", "option_a": "Earth", "option_b": "Mars", "option_c": "Jupiter", "option_d": "Saturn", "correct_option": "C"},
            {"round_number": 1, "text": "Who wrote Hamlet?", "option_a": "Dickens", "option_b": "Shakespeare", "option_c": "Twain", "option_d": "Austen", "correct_option": "B"},
            {"round_number": 2, "text": "Chemical symbol for gold?", "option_a": "Go", "option_b": "Gd", "option_c": "Au", "option_d": "Ag", "correct_option": "C"},
            {"round_number": 2, "text": "Speed of light (approx, m/s)?", "option_a": "3x10^6", "option_b": "3x10^8", "option_c": "3x10^10", "option_d": "3x10^4", "correct_option": "B"},
            {"round_number": 2, "text": "H2O is commonly known as?", "option_a": "Salt", "option_b": "Sugar", "option_c": "Water", "option_d": "Acid", "correct_option": "C"},
            {"round_number": 3, "text": "12 x 12 = ?", "option_a": "124", "option_b": "144", "option_c": "132", "option_d": "156", "correct_option": "B"},
            {"round_number": 3, "text": "Square root of 81?", "option_a": "7", "option_b": "8", "option_c": "9", "option_d": "10", "correct_option": "C"},
            {"round_number": 3, "text": "15% of 200?", "option_a": "20", "option_b": "25", "option_c": "30", "option_d": "35", "correct_option": "C"},
        ])


def create_app():
    app = Flask(__name__)
    app.secret_key = os.environ.get("SECRET_KEY", "change-me-in-production")
    app.config["MAX_CONTENT_LENGTH"] = 8 * 1024 * 1024  # 8MB cap on question-file uploads

    seed_defaults()

    app.teardown_appcontext(close_db)

    app.register_blueprint(auth_bp)
    app.register_blueprint(quiz_bp)
    app.register_blueprint(admin_bp, url_prefix="/admin")

    @app.context_processor
    def inject_globals():
        from models.quiz_status import QuizStatus
        return {"quiz_status": QuizStatus.get(get_db())}

    socketio.init_app(app)

    return app


app = create_app()


if __name__ == "__main__":
    socketio.run(app, debug=True, host="0.0.0.0", port=5000, allow_unsafe_werkzeug=True)
