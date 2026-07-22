def _row(doc):
    if doc is None or not doc.exists:
        return None
    d = doc.to_dict() or {}
    d["id"] = doc.id
    return d


class Question:
    COLLECTION = "questions"

    @staticmethod
    def by_round(db, round_number):
        docs = db.collection(Question.COLLECTION).where("round_number", "==", int(round_number)).stream()
        rows = [_row(d) for d in docs]
        rows.sort(key=lambda r: r.get("id"))
        return rows

    @staticmethod
    def all(db):
        docs = db.collection(Question.COLLECTION).stream()
        rows = [_row(d) for d in docs]
        rows.sort(key=lambda r: (r.get("round_number", 0), r.get("id")))
        return rows

    @staticmethod
    def get(db, qid):
        return _row(db.collection(Question.COLLECTION).document(str(qid)).get())

    @staticmethod
    def create(db, round_number, text, a, b, c, d, correct):
        ref = db.collection(Question.COLLECTION).document()
        ref.set({
            "round_number": int(round_number),
            "text": text,
            "option_a": a,
            "option_b": b,
            "option_c": c,
            "option_d": d,
            "correct_option": (correct or "").upper(),
        })
        return ref.id

    @staticmethod
    def bulk_create(db, rows):
        """rows: iterable of dicts with keys round_number,text,option_a..d,correct_option.
        Uses a batched write for speed on large CSV/Excel uploads."""
        batch = db.batch()
        count = 0
        for r in rows:
            ref = db.collection(Question.COLLECTION).document()
            batch.set(ref, {
                "round_number": int(r["round_number"]),
                "text": r["text"],
                "option_a": r["option_a"],
                "option_b": r["option_b"],
                "option_c": r["option_c"],
                "option_d": r["option_d"],
                "correct_option": (r["correct_option"] or "").upper(),
            })
            count += 1
            if count % 400 == 0:  # Firestore batch limit is 500 writes
                batch.commit()
                batch = db.batch()
        if count % 400 != 0:
            batch.commit()
        return count

    @staticmethod
    def delete(db, qid):
        db.collection(Question.COLLECTION).document(str(qid)).delete()

    @staticmethod
    def rounds(db):
        docs = db.collection(Question.COLLECTION).stream()
        nums = {d.to_dict().get("round_number") for d in docs}
        nums.discard(None)
        return sorted(nums)
