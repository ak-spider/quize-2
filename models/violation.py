from datetime import datetime, timezone

VALID_TYPES = {
    "tab_hidden",
    "window_blur",
    "copy_attempt",
    "cut_attempt",
    "paste_attempt",
    "context_menu",
    "devtools_shortcut",
    "devtools_open",
    "text_select",
    "fullscreen_exit",
}

MAX_VIOLATIONS = 3


def _row(doc):
    if doc is None or not doc.exists:
        return None
    d = doc.to_dict() or {}
    d["id"] = doc.id
    return d


class Violation:
    COLLECTION = "violations"

    @staticmethod
    def log(db, team_id, round_number, v_type, detail=None):
        if v_type not in VALID_TYPES:
            v_type = "other"
        db.collection(Violation.COLLECTION).document().set({
            "team_id": str(team_id),
            "round_number": int(round_number),
            "type": v_type,
            "detail": detail,
            "created_at": datetime.now(timezone.utc),
        })
        return Violation.count_for(db, team_id, round_number)

    @staticmethod
    def count_for(db, team_id, round_number):
        docs = (
            db.collection(Violation.COLLECTION)
            .where("team_id", "==", str(team_id))
            .where("round_number", "==", int(round_number))
            .stream()
        )
        return sum(1 for _ in docs)

    @staticmethod
    def list_for(db, team_id, round_number):
        docs = (
            db.collection(Violation.COLLECTION)
            .where("team_id", "==", str(team_id))
            .where("round_number", "==", int(round_number))
            .stream()
        )
        rows = [_row(d) for d in docs]
        rows.sort(key=lambda r: r.get("created_at") or datetime.min.replace(tzinfo=timezone.utc))
        return rows

    @staticmethod
    def recent(db, limit=50):
        from models.team import Team
        teams = {t["id"]: t.get("name") for t in Team.all(db)}
        docs = db.collection(Violation.COLLECTION).stream()
        rows = [_row(d) for d in docs]
        rows.sort(key=lambda r: r.get("created_at") or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        rows = rows[:limit]
        for r in rows:
            r["team_name"] = teams.get(r.get("team_id"), "(deleted team)")
        return rows

    @staticmethod
    def clear_all(db):
        for d in db.collection(Violation.COLLECTION).stream():
            d.reference.delete()
