# Deploy: Firebase Hosting + Cloud Run

## 0. One-time setup
```
npm install -g firebase-tools
```
Also install the Google Cloud SDK (`gcloud`) if you don't have it.

## 1. Firebase project
- console.firebase.google.com → create project → enable **Firestore** (Native mode)
- Project Settings → Service Accounts → Generate new private key
- Save the downloaded file as `firebase_key.json` in this folder (next to `app.py`)
- **Do not commit this file** — it's already in `.gitignore`

## 2. Set your project ID
Open `.firebaserc` and replace `YOUR_FIREBASE_PROJECT_ID` with your actual Firebase project ID.

## 3. Deploy backend to Cloud Run
```
gcloud auth login
gcloud config set project YOUR_FIREBASE_PROJECT_ID
gcloud run deploy quiz-app --source . --region us-central1 --allow-unauthenticated
```
Note: Cloud Run won't have `firebase_key.json` unless you deploy it — either:
- (a) bake it into the image (simplest, fine for a class/internal quiz), or
- (b) store it as a Secret Manager secret and mount it — safer, ask me if you want this wired in.

## 4. Connect Firebase Hosting
```
firebase login
firebase init hosting
```
- "What do you want to use as your public directory?" → `public_placeholder`
- "Configure as a single-page app?" → No
- "Set up automatic builds with GitHub?" → No (unless you want that)

This project already ships `firebase.json` with the Cloud Run rewrite pre-configured, so `firebase init` won't overwrite the important part — just confirm it doesn't wipe the `rewrites` block, or re-add it if prompted.

## 5. Deploy hosting
```
firebase deploy --only hosting
```

You'll get a live URL: `https://YOUR_FIREBASE_PROJECT_ID.web.app`

## Default admin login
`akash` / `akash2004` — change this after first deploy (Admin → seeded into `admins` Firestore collection on first boot).
