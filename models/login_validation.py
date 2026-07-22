"""Admin Controlled Login Data Validation for Teams (Firestore-backed)."""
from datetime import datetime, timezone

SETTINGS_DOC_ID = "login_validation"


class DuplicateLoginName(Exception):
    pass


def _row(doc):
    if doc is None or not doc.exists:
        return None
    d = doc.to_dict() or {}
    d["id"] = doc.id
    return d


class LoginValidationSettings:
    COLLECTION = "settings"

    @staticmethod
    def _ref(db):
        return db.collection(LoginValidationSettings.COLLECTION).document(SETTINGS_DOC_ID)

    @staticmethod
    def get(db):
        doc = LoginValidationSettings._ref(db).get()
        if not doc.exists:
            LoginValidationSettings._ref(db).set({"validation_enabled": False})
            doc = LoginValidationSettings._ref(db).get()
        d = doc.to_dict() or {}
        return {"validation_enabled": bool(d.get("validation_enabled", False))}

    @staticmethod
    def is_enabled(db):
        return LoginValidationSettings.get(db)["validation_enabled"]

    @staticmethod
    def set_enabled(db, enabled):
        LoginValidationSettings._ref(db).set({"validation_enabled": bool(enabled)}, merge=True)


class ValidTeam:
    COLLECTION = "valid_teams"

    @staticmethod
    def all(db):
        docs = db.collection(ValidTeam.COLLECTION).stream()
        rows = [_row(d) for d in docs]
        rows.sort(key=lambda r: (r.get("team_name") or "").lower())
        return rows

    @staticmethod
    def get(db, valid_team_id):
        return _row(db.collection(ValidTeam.COLLECTION).document(str(valid_team_id)).get())

    @staticmethod
    def find_by_login(db, login_name):
        name = (login_name or "").strip().lower()
        if not name:
            return None
        docs = db.collection(ValidTeam.COLLECTION).stream()
        for d in docs:
            data = d.to_dict() or {}
            if (data.get("login_name") or "").strip().lower() == name:
                row = data
                row["id"] = d.id
                return row
        return None

    @staticmethod
    def create(db, team_name, login_name, team_members=""):
        if ValidTeam.find_by_login(db, login_name) is not None:
            raise DuplicateLoginName()
        ref = db.collection(ValidTeam.COLLECTION).document()
        ref.set({
            "team_name": team_name.strip(),
            "login_name": login_name.strip(),
            "team_members": (team_members or "").strip(),
            "created_at": datetime.now(timezone.utc),
        })
        return ref.id

    @staticmethod
    def update(db, valid_team_id, team_name, login_name, team_members=""):
        existing = ValidTeam.find_by_login(db, login_name)
        if existing is not None and str(existing["id"]) != str(valid_team_id):
            raise DuplicateLoginName()
        db.collection(ValidTeam.COLLECTION).document(str(valid_team_id)).update({
            "team_name": team_name.strip(),
            "login_name": login_name.strip(),
            "team_members": (team_members or "").strip(),
        })

    @staticmethod
    def delete(db, valid_team_id):
        db.collection(ValidTeam.COLLECTION).document(str(valid_team_id)).delete()
