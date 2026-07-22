# ============================================================
#  deploy-cloudrun.ps1  —  One-click Cloud Run deployment
#  Project: quize-3e3a5
#  Run from:  c:\quize\quiz_app_firestore_socketio_v1 final 002\quiz_app\
# ============================================================

$PROJECT_ID   = "quize-3e3a5"
$SERVICE_NAME = "quiz-app"
$REGION       = "asia-south1"       # Mumbai — closest to India
$IMAGE        = "gcr.io/$PROJECT_ID/$SERVICE_NAME"

Write-Host ""
Write-Host "=======================================" -ForegroundColor Cyan
Write-Host "  Quiz App  →  Google Cloud Run Deploy" -ForegroundColor Cyan
Write-Host "  Project : $PROJECT_ID"               -ForegroundColor Cyan
Write-Host "  Region  : $REGION"                   -ForegroundColor Cyan
Write-Host "=======================================" -ForegroundColor Cyan
Write-Host ""

# ── 1. Confirm gcloud is available ──────────────────────────
if (-not (Get-Command gcloud -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: gcloud CLI not found. Restart your terminal after installing Google Cloud SDK." -ForegroundColor Red
    exit 1
}

# ── 2. Set active project ────────────────────────────────────
Write-Host "[1/6] Setting active GCP project..." -ForegroundColor Yellow
gcloud config set project $PROJECT_ID
if ($LASTEXITCODE -ne 0) { Write-Host "Failed to set project." -ForegroundColor Red; exit 1 }

# ── 3. Enable required APIs ──────────────────────────────────
Write-Host "[2/6] Enabling Cloud Run, Artifact Registry, and Build APIs..." -ForegroundColor Yellow
gcloud services enable run.googleapis.com cloudbuild.googleapis.com containerregistry.googleapis.com
if ($LASTEXITCODE -ne 0) { Write-Host "Failed to enable APIs." -ForegroundColor Red; exit 1 }

# ── 4. Authenticate Docker with GCR ─────────────────────────
Write-Host "[3/6] Authenticating Docker with Google Container Registry..." -ForegroundColor Yellow
gcloud auth configure-docker --quiet
if ($LASTEXITCODE -ne 0) { Write-Host "Docker auth failed." -ForegroundColor Red; exit 1 }

# ── 5. Build & Push Docker image ────────────────────────────
Write-Host "[4/6] Building Docker image..." -ForegroundColor Yellow
docker build -t $IMAGE .
if ($LASTEXITCODE -ne 0) { Write-Host "Docker build failed." -ForegroundColor Red; exit 1 }

Write-Host "[4/6] Pushing image to Google Container Registry..." -ForegroundColor Yellow
docker push $IMAGE
if ($LASTEXITCODE -ne 0) { Write-Host "Docker push failed." -ForegroundColor Red; exit 1 }

# ── 6. Read firebase_key.json and encode as single-line JSON ─
Write-Host "[5/6] Reading Firebase credentials..." -ForegroundColor Yellow
$FIREBASE_KEY_PATH = ".\firebase_key.json"
if (-not (Test-Path $FIREBASE_KEY_PATH)) {
    Write-Host "ERROR: firebase_key.json not found in current directory." -ForegroundColor Red
    exit 1
}
$FIREBASE_JSON = (Get-Content $FIREBASE_KEY_PATH -Raw).Trim()

# ── 7. Deploy to Cloud Run ───────────────────────────────────
Write-Host "[6/6] Deploying to Cloud Run in $REGION..." -ForegroundColor Yellow
gcloud run deploy $SERVICE_NAME `
    --image $IMAGE `
    --platform managed `
    --region $REGION `
    --allow-unauthenticated `
    --port 8080 `
    --memory 512Mi `
    --cpu 1 `
    --min-instances 0 `
    --max-instances 3 `
    --set-env-vars "FIREBASE_CREDENTIALS_JSON=$FIREBASE_JSON" `
    --set-env-vars "SECRET_KEY=$(python -c "import secrets; print(secrets.token_hex(32))")"

if ($LASTEXITCODE -ne 0) {
    Write-Host ""
    Write-Host "Deployment failed. Check the output above." -ForegroundColor Red
    exit 1
}

Write-Host ""
Write-Host "=======================================" -ForegroundColor Green
Write-Host "  DEPLOYMENT SUCCESSFUL!" -ForegroundColor Green
Write-Host "=======================================" -ForegroundColor Green
gcloud run services describe $SERVICE_NAME --region $REGION --format "value(status.url)"
Write-Host ""
Write-Host "Admin login:  /admin/  (user: akash  pass: akash2004)" -ForegroundColor Cyan
