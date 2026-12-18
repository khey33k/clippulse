#!/usr/bin/env bash
# ==============================================================================
# ClipPulse — Lanceur 1-clic Moteur Vidéo + Tunnel HTTPS Gratuit pour Lovable
# Double-clique sur ce fichier sur ton Mac pour connecter ton app Lovable (0 €)
# ==============================================================================
set -e

PROJECT_DIR="/Users/reda/.gemini/antigravity/scratch/clippulse"
BACKEND_DIR="$PROJECT_DIR/backend"
ENV_FILE="$BACKEND_DIR/.env"
export PATH="$BACKEND_DIR/.venv/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"

clear
echo "======================================================================"
echo "  ClipPulse — Moteur Vidéo Local + Tunnel HTTPS Gratuit (Lovable)"
echo "======================================================================"
echo ""

# 1. Afficher le jeton API sécurisé s'il existe
API_TOKEN=""
if [ -f "$ENV_FILE" ]; then
  API_TOKEN=$(grep '^CLIPPULSE_API_TOKEN=' "$ENV_FILE" | head -n 1 | cut -d '=' -f2- | tr -d '\r\n ')
fi

# 2. Démarrer FastAPI sur le port 8000 s'il ne tourne pas déjà
if ! lsof -i :8000 -sTCP:LISTEN >/dev/null 2>&1; then
  echo "▶ Démarrage du moteur vidéo FastAPI (port 8000)..."
  nohup "$BACKEND_DIR/.venv/bin/uvicorn" main:app --app-dir "$BACKEND_DIR" --host 0.0.0.0 --port 8000 >/tmp/clippulse_backend.log 2>&1 &
  sleep 2
else
  echo "✓ Moteur vidéo FastAPI déjà actif sur le port 8000."
fi

echo ""
echo "🔐 TON JETON API (à coller 1 seule fois dans Lovable → Moteur & App) :"
if [ -n "$API_TOKEN" ]; then
  echo "   $API_TOKEN"
else
  echo "   (Aucun jeton défini)"
fi
echo ""
echo "🌐 Ouverture du tunnel HTTPS Cloudflare gratuit..."
echo "   Copie l'adresse https://xxxx.trycloudflare.com ci-dessous"
echo "   et colle-la dans Lovable → Moteur & App → Enregistrer & tester !"
echo "   (Laisse cette fenêtre ouverte pendant que tu utilises ClipPulse)"
echo "======================================================================"
echo ""

exec cloudflared tunnel --url http://127.0.0.1:8000
