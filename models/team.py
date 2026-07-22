from datetime import datetime, timezone


def _row(doc):
    if doc is None or not doc.exists:
        return None
    d = doc.to_dict() or {}
    d["id"] = doc.id
    return d


class Team:
    COLLECTION = "teams"

    @staticmethod
    def get_by_name(db, name):
        q = db.collection(Team.COLLECTION).where("name", "==", name).limit(1).stream()
        for doc in q:
            return _row(doc)
        return None

    @staticmethod
    def get(db, team_id):
        if not team_id:
            return None
        return _row(db.collection(Team.COLLECTION).document(str(team_id)).get())

    @staticmethod
    def create(db, name, password=""):
        ref = db.collection(Team.COLLECTION).document()
        ref.set({
            "name": name,
            "password": password,
            "is_active": True,
            "created_at": datetime.now(timezone.utc),
        })
        return ref.id

    @staticmethod
    def all(db):
        docs = db.collection(Team.COLLECTION).stream()
        rows = [_row(d) for d in docs]
        rows.sort(key=lambda r: (r.get("name") or "").lower())
        return rows

    @staticmethod
    def active_count(db):
        docs = db.collection(Team.COLLECTION).where("is_active", "==", True).stream()
        return sum(1 for _ in docs)

    @staticmethod
    def delete(db, team_id):
        db.collection(Team.COLLECTION).document(str(team_id)).delete()

    @staticmethod
    def set_active(db, team_id, active):
        db.collection(Team.COLLECTION).document(str(team_id)).update({"is_active": bool(active)})

    @staticmethod
    def delete_all(db):
        for d in db.collection(Team.COLLECTION).stream():
            d.reference.delete()
