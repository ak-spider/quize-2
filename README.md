# Quiz System

Flask + Flask-SocketIO live quiz with admin-controlled rounds, real-time
push updates, CSV/Excel bulk question upload, timer, anti-cheat, and a
leaderboard. Data is stored in **Firebase Firestore** (no local database
file).

## 1. Firebase setup (required)
1. Create a project at https://console.firebase.google.com and enable
   **Firestore Database** (Native mode).
2. Project Settings → Service Accounts → **Generate new private key**.
   This downloads a JSON file.
3. Save it as `firebase_key.json` in this folder (next to `app.py`), or
   point to it with an env var instead:
   ```
   export FIREBASE_CREDENTIALS=/path/to/your-key.json
   ```
   (On Windows: `set FIREBASE_CREDENTIALS=C:\path\to\your-key.json`)

`firebase_key.json` is a secret — don't commit it to git.

## 2. Run
```
pip install -r requirements.txt
python app.py
```
Open http://localhost:5000

- Players: pick a team name (auto-registers on first login)
- Admin: http://localhost:5000/admin/login  (default `akash` / `akash2004` —
  seeded automatically into the `admins` Firestore collection on first boot)

The app runs through `socketio.run()` so real-time push works out of the
box in development. For production, run behind a WSGI server with a
worker that supports WebSockets. `async_mode` is set to `gevent` in
`app.py`, so use a gevent worker (this is exactly what the Dockerfile
does):
```
gunicorn -k gevent -w 1 app:app
```

## 3. Real-time updates (Flask-SocketIO)
- The server emits `quiz_status_changed` whenever the admin opens, closes,
  jumps, or resets a round — waiting-page students and every open admin
  dashboard update instantly instead of waiting on the next poll tick.
- The server emits `leaderboard_update` whenever a team submits a round —
  the admin leaderboard and round-control pages refresh live.

## 4. Bulk question upload (CSV / Excel)
Admin → Questions → "Bulk Upload (CSV / Excel)". Accepts `.csv`, `.xlsx`,
and `.xls`. Required columns (any order):
```
round_number, text, option_a, option_b, option_c, option_d, correct_option
```
`correct_option` must be `A`, `B`, `C`, or `D`. A sample file is linked
right on that page (`static/samples/questions_template.csv`).

## 5. Round buttons
Admin → Rounds → "Jump to Round" now has one-click **Round 1 / 2 / 3 / 4**
buttons that open that round immediately for every team (in addition to
the existing sequential Open/Close/Next controls). Add more buttons by
editing the `[1, 2, 3, 4]` list in `templates/admin/round_control.html`.

## Flow
1. Teams log in → waiting page (auto-refreshes status, now also pushed live)
2. Admin opens a round (sequentially or via a Round N button) → teams
   auto-redirected to quiz
3. Teams submit (or timer auto-submits) → round_finished
4. Admin closes round, advances to next, repeats
5. Admin clicks Finish Quiz → all teams see thank_you with leaderboard

## Firestore collections
`teams`, `questions`, `results` (doc id `<team_id>_<round_number>`),
`violations`, `quiz_status` (single doc `status`), `admins`,
`settings` (single doc `login_validation`), `valid_teams`.
