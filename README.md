# ClipPulse — Studio IA de Clips Viraux (TikTok, Reels, Shorts)

Application web & PWA iPhone (100% compatible **Lovable**) couplée à un moteur vidéo **Python + yt-dlp + FFmpeg + IA** pour transformer automatiquement n'importe quelle vidéo YouTube en clips 9:16 prêts pour les **Pour Toi**.

## Fonctionnalités incluses

- **Extraction automatique depuis lien YouTube** : détecte les moments à plus fort potentiel viral (Hook 3s, Rétention, Émotion, Rythme) via **Gemini 2.5 Flash**, **OpenAI GPT-4o-mini**, ou le moteur heuristique local.
- **Durées au choix** : presets rapides `15s`, `30s`, `45s`, `60s+` (monétisable), `90s`, ou plage **personnalisée** (min/max).
- **Montage Génération TikTok (FFmpeg 1080×1920 9:16)** :
  - 3 modes de recadrage : `Auto 9:16` (avec zoom dynamique anti-ennui), `Flou Cinéma`, `Split Screen`.
  - Sous-titres karaoké mot-à-mot animés : `Hormozi Bold`, `MrBeast Pop`, `Néon TikTok`, `Minimal Luxe`, ou sans texte.
  - Bannière Hook visuelle dans les 3,5 premières secondes.
  - Rythme réglable (`1.0x`, `1.05x`, `1.10x`) + normalisation audio EBU R128 (`loudnorm`).
- **Radar Idées Virales (Pour Toi)** : suggestions de vidéos YouTube par niche (Podcasts, Business, Tech & IA, Sport, Humour, Storytelling, Gaming) avec hooks recommandés et bouton 1-clic *« Clipper cette vidéo »*.
- **PWA iPhone native** : barre de navigation basse style iOS, safe-area Dynamic Island/Home bar, icône écran d'accueil, partage natif iOS.

---

## 1. Mettre le site sur Lovable

1. Crée un dépôt GitHub et pousse tout ce dossier :
   ```bash
   git init
   git add .
   git commit -m "Initial ClipPulse studio"
   git branch -M main
   git remote add origin https://github.com/<ton-compte>/clippulse.git
   git push -u origin main
   ```
2. Dans **Lovable**, importe ton dépôt GitHub (la racine contient directement le projet Vite + React + TypeScript + Tailwind standard).
3. Même sans backend connecté, l'app fonctionne immédiatement en **Mode Démo interactif** pour tester et personnaliser le design dans Lovable.

---

## 2. Déployer le moteur vidéo réel (`/backend`)

Pour télécharger réellement les vidéos YouTube et exporter les fichiers MP4 9:16 montés :

### Option rapide : Railway ou Render (Docker inclus)
1. Crée un nouveau service sur **Railway** (ou **Render**) connecté au même dépôt GitHub.
2. Défini le **Root Directory** sur `backend` (le `Dockerfile` installe automatiquement Python 3.12, `ffmpeg`, `yt-dlp` et les polices).
3. Ajoute la variable d'environnement :
   - `GEMINI_API_KEY` *(recommandé — gratuit sur Google AI Studio)* ou `OPENAI_API_KEY`.
4. Copie l'URL publique de ton serveur (ex: `https://clippulse-api.up.railway.app`) et colle-la dans l'onglet **Studio** de l'app (ou dans `VITE_API_URL`).

---

## 3. Installer sur ton iPhone

1. Ouvre l'URL publiée de ton app Lovable dans **Safari** sur iPhone.
2. Appuie sur le bouton **Partager** (carré avec flèche vers le haut).
3. Choisis **« Sur l'écran d'accueil »** → **Ajouter**.
4. Lance **ClipPulse** en plein écran comme une vraie application iOS !

---

## 4. Tester en local sur Mac

### Frontend
```bash
npm install
npm run dev
```

### Backend vidéo
```bash
brew install ffmpeg
cd backend
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn main:app --reload --port 8000
```
