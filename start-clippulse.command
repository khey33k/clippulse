#!/bin/zsh
set -e
export PATH="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:$PATH"
DIR="$(cd "$(dirname "$0")" && pwd)"

echo "🚀 Lancement de ClipPulse Studio (Frontend + Moteur Vidéo FFmpeg)..."

# Démarre le backend Python FastAPI sur le port 8000
(
  cd "$DIR/backend"
  source .venv/bin/activate
  uvicorn main:app --host 0.0.0.0 --port 8000
) &
BACKEND_PID=$!

trap "kill $BACKEND_PID 2>/dev/null || true" EXIT INT TERM

echo "✅ Backend FFmpeg/yt-dlp actif sur http://localhost:8000"
echo "✅ Interface Mac : http://localhost:8080"
echo "📱 Interface iPhone (même Wi-Fi) : regarde l'adresse Network ci-dessous"

cd "$DIR"
npm run dev
