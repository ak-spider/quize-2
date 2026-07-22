from werkzeug.security import generate_password_hash, check_password_hash


class Admin:
    COLLECTION = "admins"

    @staticmethod
    def check(db, username, password):
        doc = db.collection(Admin.COLLECTION).document(username).get()
        if not doc.exists:
            return False
        stored = doc.to_dict().get("password") or ""
        # Supports both the new hashed format and any pre-existing
        # plaintext row from before this fix, so an old seeded admin
        # doc doesn't get silently locked out.
        if stored.startswith("pbkdf2:") or stored.startswith("scrypt:"):
            return check_password_hash(stored, password)
        return stored == password

    @staticmethod
    def ensure_seed(db, username, password):
        ref = db.collection(Admin.COLLECTION).document(username)
        if not ref.get().exists:
            ref.set({"username": username, "password": generate_password_hash(password)})
