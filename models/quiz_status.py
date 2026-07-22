from datetime import datetime

DATETIME_FMT = "%Y-%m-%dT%H:%M"

STATUS_DOC_ID = "status"

DEFAULTS = {
    "current_round": 1,
    "round_open": False,
    "finished": False,
    "round_duration": 60,
    "start_datetime": None,
    "quiz_started": False,
    "auto_advance": False,
    "opened_rounds": [],
}


class QuizStatus:
    COLLECTION = "quiz_status"

    @staticmethod
    def _ref(db):
        return db.collection(QuizStatus.COLLECTION).document(STATUS_DOC_ID)

    @staticmethod
    def get(db):
        doc = QuizStatus._ref(db).get()
        if not doc.exists:
            QuizStatus._ref(db).set(DEFAULTS)
            doc = QuizStatus._ref(db).get()
        row = dict(DEFAULTS)
        row.update(doc.to_dict() or {})
        return row

    @staticmethod
    def update(db, **kwargs):
        if not kwargs:
            return
        QuizStatus._ref(db).set(kwargs, merge=True)

    # ---------------------------------------------------------------
    # Scheduling helpers
    # ---------------------------------------------------------------
    @staticmethod
    def parse_start(value):
        if not value:
            return None
        try:
            return datetime.strptime(value, DATETIME_FMT)
        except ValueError:
            try:
                return datetime.strptime(value, "%Y-%m-%d %H:%M:%S")
            except ValueError:
                return None

    @staticmethod
    def set_schedule(db, start_datetime_str):
        start = QuizStatus.parse_start(start_datetime_str)
        QuizStatus.update(db, start_datetime=start.strftime(DATETIME_FMT) if start else None)

    @staticmethod
    def clear_schedule(db):
        QuizStatus.update(db, start_datetime=None)

    @staticmethod
    def schedule_label(row, now=None):
        if not row["start_datetime"]:
            return "Not Scheduled"
        if row["quiz_started"]:
            return "Live"
        start = QuizStatus.parse_start(row["start_datetime"])
        if start is None:
            return "Not Scheduled"
        now = now or datetime.now()
        return "Live" if now >= start else "Upcoming"

    @staticmethod
    def is_locked_by_schedule(row, now=None):
        if row["quiz_started"]:
            return False
        if not row["start_datetime"]:
            return False
        start = QuizStatus.parse_start(row["start_datetime"])
        if start is None:
            return False
        now = now or datetime.now()
        return now < start

    @staticmethod
    def maybe_auto_start(db):
        row = QuizStatus.get(db)
        if row["finished"] or row["quiz_started"] or not row["start_datetime"]:
            return row
        start = QuizStatus.parse_start(row["start_datetime"])
        if start is not None and datetime.now() >= start:
            QuizStatus.open_round(db)
            try:
                from app import socketio
                socketio.emit("quiz_status_changed", {}, namespace="/")
            except Exception:
                pass
            row = QuizStatus.get(db)
        return row

    @staticmethod
    def set_auto_advance(db, enabled):
        QuizStatus.update(db, auto_advance=bool(enabled))

    @staticmethod
    def try_auto_advance(db):
        from models.question import Question

        row = QuizStatus.get(db)
        if not row["auto_advance"] or row["finished"] or not row["round_open"]:
            return row

        from models.result import Result
        if not Result.all_teams_submitted(db, row["current_round"]):
            return row

        next_round = row["current_round"] + 1
        if Question.by_round(db, next_round):
            QuizStatus.next_round(db)
            QuizStatus.open_round(db)
        else:
            QuizStatus.finish(db)
        return QuizStatus.get(db)

    # ---------------------------------------------------------------
    # Per-team independent round progression
    # ---------------------------------------------------------------
    @staticmethod
    def get_opened_rounds(row):
        raw = row.get("opened_rounds") or []
        return sorted({int(x) for x in raw})

    @staticmethod
    def team_round_status(db, row, team_id):
        from models.result import Result
        from models.question import Question

        if row["finished"]:
            return {"mode": "finished"}

        opened = QuizStatus.get_opened_rounds(row)

        if not row["round_open"]:
            return {"mode": "waiting", "round_number": row["current_round"]}

        for r in opened:
            if not Result.for_team_round(db, team_id, r):
                return {"mode": "active", "round_number": r}

        all_rounds = Question.rounds(db)
        if opened and all_rounds and max(opened) >= max(all_rounds):
            return {"mode": "finished"}

        next_round = (max(opened) + 1) if opened else row["current_round"]
        return {"mode": "waiting", "round_number": next_round}

    # ---------------------------------------------------------------
    @staticmethod
    def open_round(db):
        row = QuizStatus.get(db)
        opened = QuizStatus.get_opened_rounds(row)
        if row["current_round"] not in opened:
            opened.append(row["current_round"])
        QuizStatus.update(db, round_open=True, quiz_started=True, opened_rounds=sorted(opened))

    @staticmethod
    def close_round(db):
        QuizStatus.update(db, round_open=False)

    @staticmethod
    def next_round(db):
        s = QuizStatus.get(db)
        QuizStatus.update(db, current_round=s["current_round"] + 1, round_open=False)

    @staticmethod
    def goto_round(db, round_number):
        """Jump directly to a specific round number (admin "Round N"
        button) and open it immediately, adding it to opened_rounds so
        teams still finishing an earlier round keep access to it."""
        row = QuizStatus.get(db)
        opened = QuizStatus.get_opened_rounds(row)
        round_number = int(round_number)
        if round_number not in opened:
            opened.append(round_number)
        QuizStatus.update(
            db,
            current_round=round_number,
            round_open=True,
            quiz_started=True,
            finished=False,
            opened_rounds=sorted(opened),
        )

    @staticmethod
    def finish(db):
        QuizStatus.update(db, finished=True, round_open=False)

    @staticmethod
    def reset(db):
        QuizStatus.update(
            db,
            current_round=1,
            round_open=False,
            finished=False,
            quiz_started=False,
            opened_rounds=[],
        )

    @staticmethod
    def set_duration(db, seconds):
        QuizStatus.update(db, round_duration=int(seconds))
