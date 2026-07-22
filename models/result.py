from datetime import datetime, timezone


def _row(doc):
    if doc is None or not doc.exists:
        return None
    d = doc.to_dict() or {}
    d["id"] = doc.id
    return d


def _doc_id(team_id, round_number):
    return f"{team_id}_{round_number}"


class Result:
    COLLECTION = "results"

    @staticmethod
    def upsert(db, team_id, round_number, score, violation_count=0, auto_submitted=False):
        ref = db.collection(Result.COLLECTION).document(_doc_id(team_id, round_number))
        ref.set({
            "team_id": str(team_id),
            "round_number": int(round_number),
            "score": int(score),
            "violation_count": int(violation_count),
            "auto_submitted": bool(auto_submitted),
            "submitted_at": datetime.now(timezone.utc),
        })

    @staticmethod
    def for_team_round(db, team_id, round_number):
        return _row(db.collection(Result.COLLECTION).document(_doc_id(team_id, round_number)).get())

    @staticmethod
    def _all(db):
        return [_row(d) for d in db.collection(Result.COLLECTION).stream()]

    @staticmethod
    def leaderboard(db):
        """Same ranking rules as before:
          1. Highest total score wins.
          2. Fewer violations breaks a score tie.
          3. Earliest final submission breaks a further tie.
        Equal on all three -> shared rank (1,1,3 style)."""
        from models.team import Team

        results = Result._all(db)
        teams = {t["id"]: t for t in Team.all(db)}

        agg = {}
        for t_id, t in teams.items():
            agg[t_id] = {
                "id": t_id,
                "name": t.get("name"),
                "total": 0,
                "rounds_played": 0,
                "violations": 0,
                "last_submitted_at": None,
            }

        for r in results:
            t_id = r.get("team_id")
            if t_id not in agg:
                continue
            a = agg[t_id]
            a["total"] += r.get("score", 0)
            a["rounds_played"] += 1
            a["violations"] += r.get("violation_count", 0)
            ts = r.get("submitted_at")
            if ts and (a["last_submitted_at"] is None or ts > a["last_submitted_at"]):
                a["last_submitted_at"] = ts

        data = list(agg.values())

        def sort_key(row):
            last = row["last_submitted_at"] or datetime.max.replace(tzinfo=timezone.utc)
            return (-row["total"], row["violations"], last, (row["name"] or "").lower())

        data.sort(key=sort_key)

        rank = 0
        prev_tie_key = None
        for i, row in enumerate(data, start=1):
            tie_key = (row["total"], row["violations"], row["last_submitted_at"])
            if tie_key != prev_tie_key:
                rank = i
            row["rank"] = rank
            prev_tie_key = tie_key

        return data

    @staticmethod
    def round_results(db, round_number):
        from models.team import Team
        teams = {t["id"]: t for t in Team.all(db)}
        docs = db.collection(Result.COLLECTION).where("round_number", "==", int(round_number)).stream()
        rows = []
        for d in docs:
            r = _row(d)
            t = teams.get(r.get("team_id"))
            rows.append({
                "name": t.get("name") if t else "(deleted team)",
                "score": r.get("score", 0),
                "violation_count": r.get("violation_count", 0),
                "auto_submitted": r.get("auto_submitted", False),
            })
        rows.sort(key=lambda r: (-r["score"], r["violation_count"], r["name"] or ""))
        return rows

    @staticmethod
    def submitted_count(db, round_number):
        docs = db.collection(Result.COLLECTION).where("round_number", "==", int(round_number)).stream()
        return sum(1 for _ in docs)

    @staticmethod
    def all_teams_submitted(db, round_number):
        from models.team import Team
        total_teams = Team.active_count(db)
        if total_teams == 0:
            return False
        active_ids = {t["id"] for t in Team.all(db) if t.get("is_active")}
        docs = db.collection(Result.COLLECTION).where("round_number", "==", int(round_number)).stream()
        submitted = sum(1 for d in docs if d.to_dict().get("team_id") in active_ids)
        return submitted >= total_teams

    @staticmethod
    def reset_all(db):
        from models.violation import Violation
        for d in db.collection(Result.COLLECTION).stream():
            d.reference.delete()
        Violation.clear_all(db)

    @staticmethod
    def latest_for_team(db, team_id):
        docs = list(db.collection(Result.COLLECTION).where("team_id", "==", str(team_id)).stream())
        if not docs:
            return None
        rows = [_row(d) for d in docs]
        rows.sort(key=lambda r: r.get("submitted_at") or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        return rows[0]

    @staticmethod
    def all_rows_desc(db):
        rows = Result._all(db)
        rows.sort(key=lambda r: r.get("submitted_at") or datetime.min.replace(tzinfo=timezone.utc), reverse=True)
        return rows

    @staticmethod
    def delete(db, result_id):
        db.collection(Result.COLLECTION).document(str(result_id)).delete()

    @staticmethod
    def clear_all(db):
        for d in db.collection(Result.COLLECTION).stream():
            d.reference.delete()
