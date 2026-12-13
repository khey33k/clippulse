# ClipPulse V3 — Studio IA de Clips Viraux (TikTok, Reels, Shorts)

Studio web & PWA iPhone 18 Pro **100 % local (0 €)** couplé à un moteur vidéo **Python (FastAPI) + yt-dlp + FFmpeg + OpenCV YuNet + Pillow + Edge-TTS + Gemini 2.5 Flash**.

## Les 5 modes de montage

1. **Meilleurs Moments (`best_moments`)** — Lien YouTube → détection IA des séquences virales (découpe chirurgicale rapide sur podcasts longs), suivi visage YuNet, jump-cuts silences, Whisper local optionnel, split-screen rétention, sous-titres karaoké, musique Auto-Ducking & watermark `@clip.rd`.
2. **Edit / Core (`edit_core`)** — Compilation multi-liens (1 à 4 vidéos YouTube avec quotas équilibrés & alternance round-robin), 4 ambiances (`nostalgie_core`, `hard_edit`, `funny_core`, `dark_street`), synthé Slowed+Reverb 78 BPM ou import MP3 perso avec détection auto du BPM & beat-drop, flashs synchronisés et étalonnage cinéma.
3. **Morale 2D (`motion_2d`)** — Paraboles psychologiques animées 30fps anti-aliasées (22 scènes vectorielles dédiées + art vectoriel FLUX.1 + crossfades 0,20s + voix off neurale FR).
4. **Histoire + Voix Off (`story_voiceover`)** — Histoires narrées 9:16 depuis idées IA, sujet perso ou lien YouTube : illustrations FLUX.1 uniques / B-roll HD / photos CC + Ken Burns 30fps + transitions `xfade` + SFX synchronisés.
5. **Décryptage Clip (`music_breakdown`)** — Analyse visuelle Gemini Vision des plans réels d'un clip musical avec effet Freeze-Frame Zoom Loupe, réticule néon, badges `DÉTAIL #1..N` et voix off explicative.

## Outils Studio inclus

- **Éditeur Pro de Clip** : titre/hook, 3 Hooks A/B IA, correcteur de sous-titres inline, cover 9:16, transfert iPhone express par QR Code.
- **Planning Auto (1 clip / jour)** : créneaux de pics TikTok France, notifications iPhone (`ntfy.sh`), Webhooks (Make / Zapier / Discord) et TikTok Content Posting API.
- **Mode Série Batch** : génération multi-épisodes (`PARTIE 1/N..N/N`) avec planification automatique.
- **Session YouTube & Stockage Mac** : import `cookies.txt` en 1 clic, import de musiques MP3 perso et nettoyage disque 1-clic.

---

## Architecture du dépôt

```text
├── src/                        # Frontend React 18 + TypeScript + Tailwind CSS (Vite, port 8080)
│   ├── App.tsx                 # État global, polling jobs, sync backend, routing légal
│   ├── lib/api.ts              # Client API typé (proxy /api -> 127.0.0.1:8000)
│   ├── lib/audioPreview.ts     # Préécoute Web Audio des presets musicaux
│   ├── data/demoData.ts        # Presets, styles karaoké, extractYoutubeId()
│   ├── types/clip.ts           # Contrats TypeScript complets
│   └── components/             # CreateView (shell 5 modes), BestMomentsPanel, BatchSeriesPanel,
│                               # EditCorePanel, StoryStudioPanel, MoraleStudioPanel,
│                               # MusicBreakdownPanel, LivePhonePreview, ClipsView,
│                               # ClipEditorModal, ScheduleView, SettingsView, TrendsView
└── backend/                    # Backend FastAPI (Uvicorn, port 8000)
    ├── main.py                 # Point d'entrée FastAPI, middleware API token, montage /media
    ├── models.py               # Modèles Pydantic v2 & validateurs YouTube
    ├── core/
    │   └── state.py            # Répertoires, verrous, persistance atomique, cache source & scheduler
    ├── pipelines/
    │   ├── video_pipelines.py  # Pipelines async : Meilleurs Moments, Décryptage Clip, Edit/Core
    │   └── story_pipelines.py  # Pipelines async : Histoire Voix Off, Morale 2D, Série Batch
    ├── routers/
    │   ├── config.py           # /api/health, clés IA, cookies YouTube, LAN & nettoyage disque
    │   ├── assets.py           # Musiques perso, split-screen rétention, audio Edit/Core
    │   ├── jobs.py             # Idées IA, tendances & lancement/suivi des jobs
    │   ├── clips.py            # Liste, édition, sous-titres, hooks A/B, cover, QR & téléchargement
    │   └── schedule.py         # Planning 1/jour, auto-queue & canaux de publication
    ├── tests/                  # Suite pytest (sécurité, API/routeurs, analyzer, scheduler, jump-cuts)
    └── services/
        ├── security.py         # URL YouTube canoniques, anti-SSRF webhooks, .env & uploads bornés
        ├── youtube.py          # yt-dlp (cookies, JS runtime, découpe chirurgicale, VTT)
        ├── analyzer.py         # Scoring viral (Gemini 2.5 Flash / OpenAI / heuristique)
        ├── editor.py           # Montage FFmpeg 9:16, ASS/PNG karaoké, Auto-Ducking
        ├── core_editor.py      # Moteur Edit / Core multi-sources + BPM/Beat-Drop
        ├── motion_explainer.py # Script & pipeline Morale 2D
        ├── morale_renderer.py  # Rendu 2D anti-aliasé 30fps (22 scènes)
        ├── story_engine.py     # Pipeline Histoire + FLUX.1 + B-roll + Openverse
        ├── music_breakdown.py  # Décryptage clip Gemini Vision + Freeze Loupe
        ├── character_animator.py # Fallback animation personnage 30fps
        ├── face_tracker.py     # Détection & recadrage visage OpenCV YuNet
        ├── voiceover.py        # Edge-TTS neural FR + fallback macOS say
        ├── transcriber.py      # Transcription Whisper local optionnelle
        ├── silence_cutter.py   # Jump-cuts silences & remapping sous-titres
        ├── transitions.py      # Enchaînements FFmpeg xfade synchronisés
        ├── music.py / sfx.py   # Synthèse musicale & sound design (boom/whoosh/shutter)
        ├── retention_bg.py     # Vidéos split-screen rétention
        ├── viral_pack.py       # Cover 9:16, QR Code LAN, 3 Hooks A/B, plans série
        ├── trends.py           # Radar tendances YouTube
        └── scheduler.py        # Scheduler auto 1/jour (Europe/Paris)
```

---

## Démarrage en local (Mac)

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
uvicorn main:app --host 0.0.0.0 --port 8000
```

### Vérifications rapides
```bash
# TypeScript strict + build production
npx tsc --noEmit --noUnusedLocals --noUnusedParameters
npm run build

# Syntaxe Python backend (tous les modules)
backend/.venv/bin/python -m compileall -q backend/main.py backend/models.py backend/core backend/pipelines backend/routers backend/services backend/tests
```

---

## Sécurité & déploiement

- **Local (Mac)** : rien à configurer, tout fonctionne comme avant.
- **Backend exposé sur Internet (Render, Railway…)** : définis **`CLIPPULSE_API_TOKEN`** (généré automatiquement par `render.yaml`). Toutes les routes `/api/*` exigent alors l'en-tête `X-API-Key`; saisis le jeton dans *Réglages → Jeton d'API*. Sans cela, n'importe qui peut lancer des jobs, lire/écraser tes clés IA et supprimer tes clips.
- Mets aussi `CORS_ORIGINS` sur l'URL exacte de ton frontend plutôt que `*`.
- Seuls `/media/clips` et `/media/thumbs` sont servis publiquement ; `youtube_cookies.txt`, la config de publication et les index ne sont jamais exposés.
- Les liens YouTube sont validés strictement puis reconstruits en URL canonique avant d'être transmis à `yt-dlp` (aucune injection d'option possible) ; les webhooks refusent les adresses privées/locales (SSRF) ; les valeurs écrites dans `.env` refusent les retours à la ligne.

## Tests & CI

```bash
cd backend && pip install -r requirements-dev.txt && pytest -q tests
```
La CI GitHub (`.github/workflows/ci.yml`) exécute typecheck + build du frontend, compilation Python et tests backend à chaque push.
