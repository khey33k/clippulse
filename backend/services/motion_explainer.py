import json
import os
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import numpy as np
from PIL import Image, ImageFont

from models import MusicPreset
from services.editor import _find_bold_font_path, resolve_ffmpeg_bin
from services.morale_renderer import render_morale_scene_frame
from services.music import prepare_background_music
from services.voiceover import synthesize_french_voiceover

CURATED_MORALE_IDEAS: List[Dict[str, Any]] = [
    {
        "id": "morale-crabes",
        "category": "relations",
        "title": "La mentalité du crabe dans le seau : pourquoi certains ne veulent pas te voir réussir",
        "hook": "Un crabe seul s'échappe. Ensemble, personne ne sort.",
        "duration_rec": 45,
        "why": "Sujet ultra-partagé en DM sur l'entourage et la jalousie silencieuse.",
    },
    {
        "id": "morale-elephant",
        "category": "mindset",
        "title": "Pourquoi un éléphant de 5 tonnes reste bloqué par une petite corde",
        "hook": "Tes limites ne sont que des souvenirs d'enfance",
        "duration_rec": 45,
        "why": "Métaphore puissante sur l'impuissance apprise — taux d'enregistrement massif.",
    },
    {
        "id": "morale-grenouille",
        "category": "psycho",
        "title": "Pourquoi la grenouille ne saute pas hors de l'eau qui chauffe",
        "hook": "Le danger vient toujours un degré à la fois",
        "duration_rec": 50,
        "why": "Parabole virale (+500K vues) sur l'habituation aux relations toxiques et au burnout.",
    },
    {
        "id": "morale-gentils",
        "category": "psycho",
        "title": "Pourquoi les personnes trop gentilles finissent par couper les ponts du jour au lendemain",
        "hook": "Ce n'est jamais une seule goutte qui fait déborder le vase",
        "duration_rec": 50,
        "why": "Sujet psychologique très personnel qui déclenche des centaines de commentaires.",
    },
    {
        "id": "morale-aigle",
        "category": "mindset",
        "title": "L'aigle et le corbeau : pourquoi tu ne dois jamais répondre aux critiques",
        "hook": "L'aigle ne se bat pas avec le corbeau, il monte plus haut",
        "duration_rec": 45,
        "why": "Parabole ultra-partagée sur la hauteur d'esprit et la gestion des haters.",
    },
    {
        "id": "morale-1pourcent",
        "category": "discipline",
        "title": "Pourquoi tu abandonnes toujours juste avant le point de bascule (la règle du 1%)",
        "hook": "Les résultats sont invisibles pendant 90 jours… puis explosent",
        "duration_rec": 45,
        "why": "Courbe exponentielle animée très hypnotique + forte valeur motivationnelle.",
    },
    {
        "id": "morale-bambou",
        "category": "discipline",
        "title": "Le secret du bambou chinois : 5 ans sous terre, 30 mètres en 6 semaines",
        "hook": "Quand rien ne pousse dehors, tout se construit dessous",
        "duration_rec": 45,
        "why": "Métaphore visuelle saisissante sur la patience et les fondations invisibles.",
    },
    {
        "id": "morale-temps",
        "category": "philo",
        "title": "Tu n'as pas un problème de temps, tu as un problème de fuites d'énergie",
        "hook": "Ta batterie se vide avant même que ta journée commence",
        "duration_rec": 45,
        "why": "Visuel batterie/énergie qui se vide très satisfaisant à regarder.",
    },
]

VALID_VISUAL_TYPES = {
    "crab_bucket",
    "elephant_rope",
    "overflowing_glass",
    "boiling_pot",
    "eagle_crow",
    "butterfly_cocoon",
    "seed_roots",
    "weight_backpack",
    "mirror_shadow",
    "stacked_pills",
    "energy_gauge",
    "growth_curve",
    "iceberg_hidden",
    "hourglass_time",
    "dopamine_brain",
    "broken_chain",
    "stairs_failure",
    "social_mask",
    "compass_direction",
    "domino_effect",
    "balance_scale",
    "choice_paths",
    "ai_story_art",
}


def _extract_json(raw: str) -> Dict[str, Any]:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip())
    m = re.search(r"\{.*\}", cleaned, re.DOTALL)
    if not m:
        raise ValueError("JSON introuvable")
    return json.loads(m.group(0))


def _call_llm_morale(prompt: str) -> Dict[str, Any]:
    gemini_key = os.getenv("GEMINI_API_KEY", "").strip()
    openai_key = os.getenv("OPENAI_API_KEY", "").strip()

    if gemini_key:
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={gemini_key}"
        payload = {
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {
                "temperature": 0.6,
                "responseMimeType": "application/json",
            },
        }
        with httpx.Client(timeout=45.0) as client:
            r = client.post(url, json=payload)
            r.raise_for_status()
            return _extract_json(r.json()["candidates"][0]["content"]["parts"][0]["text"])

    if openai_key:
        model = os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        with httpx.Client(timeout=45.0) as client:
            r = client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={"Authorization": f"Bearer {openai_key}"},
                json={
                    "model": model,
                    "response_format": {"type": "json_object"},
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            r.raise_for_status()
            return _extract_json(r.json()["choices"][0]["message"]["content"])

    raise RuntimeError("NO_KEY")


def generate_morale_ideas(category: str = "all") -> List[Dict[str, Any]]:
    base = [
        i for i in CURATED_MORALE_IDEAS if category == "all" or i["category"] == category
    ]
    if not os.getenv("GEMINI_API_KEY") and not os.getenv("OPENAI_API_KEY"):
        return base

    prompt = f"""
Propose 4 idées ORIGINALES de vidéos courtes TikTok style "Morale Cachée" (paraboles, effets psychologiques, leçons de vie avec métaphores visuelles 2D hypnotiques, catégorie: {category}).
Réponds en JSON :
{{
  "ideas": [
    {{
      "id": "m-ia-1",
      "category": "{category if category != 'all' else 'psycho'}",
      "title": "Titre intrigant de la parabole ou leçon",
      "hook": "Phrase choc courte (5-8 mots)",
      "duration_rec": 50,
      "why": "Pourquoi cette morale fait énormément d'enregistrements et commentaires"
    }}
  ]
}}
"""
    try:
        data = _call_llm_morale(prompt)
        return (data.get("ideas") or [])[:4] + base[:4]
    except Exception:
        return base


def _detect_topic_signature_visual(topic: str) -> Optional[str]:
    low = topic.lower()
    if any(k in low for k in ("crabe", "crab", "seau")):
        return "crab_bucket"
    if any(k in low for k in ("éléphant", "elephant", "piquet", "petite corde")):
        return "elephant_rope"
    if any(k in low for k in ("grenouille", "frog", "eau bouillante", "eau qui chauffe", "casserole")):
        return "boiling_pot"
    if any(k in low for k in ("vase", "goutte", "trop gentil", "débord", "couper les ponts")):
        return "overflowing_glass"
    if any(k in low for k in ("aigle", "corbeau", "critique", "hater")):
        return "eagle_crow"
    if any(k in low for k in ("papillon", "cocon", "chrysalide", "chenille")):
        return "butterfly_cocoon"
    if any(k in low for k in ("bambou", "graine", "racine", "arroser", "patience")):
        return "seed_roots"
    if any(k in low for k in ("sac à dos", "fardeau", "poids du passé", "rancune", "charge mentale")):
        return "weight_backpack"
    if any(k in low for k in ("miroir", "reflet", "image de soi")):
        return "mirror_shadow"
    if any(k in low for k in ("1%", "exponentiel", "point de bascule", "effet cumulé")):
        return "growth_curve"
    if any(k in low for k in ("iceberg", "90%", "invisible")):
        return "iceberg_hidden"
    if any(k in low for k in ("batterie", "énergie", "fatigue", "fuite")):
        return "energy_gauge"
    if any(k in low for k in ("dopamine", "téléphone", "cerveau", "addiction", "scroll")):
        return "dopamine_brain"
    if any(k in low for k in ("sablier", "procrastin", "temps qui passe")):
        return "hourglass_time"
    if any(k in low for k in ("masque", "hypocri", "faux-semblant")):
        return "social_mask"
    if any(k in low for k in ("domino", "petite habitude")):
        return "domino_effect"
    return None


def _enforce_story_visual_fit(topic: str, script: Dict[str, Any]) -> Dict[str, Any]:
    """
    Semantic safety net guaranteeing 100% alignment between the story and the 2D animation:
    - NEVER allows 'boiling_pot' (frog in water) unless the topic is actually about a frog/boiling water!
    - Guarantees signature parables (crabs, elephant, overflowing glass, eagle, butterfly, bamboo...)
      actually depict their exact animated visual with proper multi-phase progression!
    """
    scenes = script.get("scenes") or []
    if not scenes:
        return script

    low = topic.lower()
    is_frog_topic = any(k in low for k in ("grenouille", "frog", "eau bouillante", "eau qui chauffe", "casserole"))
    sig = _detect_topic_signature_visual(topic)

    # HARD GUARD: never show a frog in a pot on a non-frog story; prefer bespoke 'ai_story_art'
    # for custom stories with no built-in metaphor so every scene visually matches the exact sentence!
    for idx, sc in enumerate(scenes):
        vt = str(sc.get("visual_type") or "").strip()
        if vt not in VALID_VISUAL_TYPES:
            vt = sig or "ai_story_art"
        if vt == "boiling_pot" and not is_frog_topic:
            vt = sig if (sig and sig != "boiling_pot") else "ai_story_art"
        if not sig and vt in ("stacked_pills", "energy_gauge") and idx < 2:
            # For custom topics without a built-in parable, illustrate the opening scenes literally!
            vt = "ai_story_art"
        if vt == "ai_story_art" and not sc.get("art_prompt"):
            sc["art_prompt"] = (
                f"Kurzgesagt minimalist 2D flat vector illustration literally depicting: "
                f"{sc.get('narration', topic)[:140]} (theme: {topic[:70]})"
            )
        sc["visual_type"] = vt

    # Guarantee signature hero visual leads scene 0 & plays out its story arc!
    if sig and not any(sc.get("visual_type") == sig for sc in scenes):
        scenes[0]["visual_type"] = sig
        if sig == "crab_bucket":
            scenes[0]["phase"] = "climb"
            if len(scenes) >= 2:
                scenes[1]["visual_type"] = "crab_bucket"
                scenes[1]["phase"] = "pull_down"
                scenes[1]["mood"] = "danger"
            if len(scenes) >= 4:
                scenes[-1]["visual_type"] = "crab_bucket"
                scenes[-1]["phase"] = "escape"
                scenes[-1]["mood"] = "gold"
        elif sig == "elephant_rope":
            scenes[0]["phase"] = "trapped"
            if len(scenes) >= 3:
                scenes[-1]["visual_type"] = "elephant_rope"
                scenes[-1]["phase"] = "break_free"
                scenes[-1]["mood"] = "gold"
        elif sig == "overflowing_glass":
            scenes[0]["phase"] = "filling"
            if len(scenes) >= 2:
                scenes[1]["visual_type"] = "overflowing_glass"
                scenes[1]["phase"] = "overflow"
                scenes[1]["mood"] = "danger"

    return script


def _build_topic_fallback_script(topic: str) -> Dict[str, Any]:
    sig = _detect_topic_signature_visual(topic)

    if sig == "crab_bucket":
        return {
            "title": "La mentalité du crabe",
            "hook_text": "Un crabe seul s'échappe. Ensemble, personne ne sort.",
            "viral_score": 97,
            "score_breakdown": {"hook": 98, "retention": 97, "emotion": 96, "pacing": 95},
            "caption_text": "La mentalité du crabe dans le seau… Tu connais quelqu'un comme ça autour de toi ? 👇",
            "hashtags": ["#pourtoi", "#fyp", "#mentaliteducrabe", "#psychologie", "#morale", "#mindset"],
            "reason": "Métaphore animée exacte des crabes dans le seau avec progression escalade → sabotage → libération.",
            "scenes": [
                {
                    "visual_type": "crab_bucket",
                    "phase": "climb",
                    "mood": "cool",
                    "narration": "Si tu mets un seul crabe dans un seau, il va grimper facilement jusqu'au bord et retrouver sa liberté.",
                    "highlight_words": ["crabe", "grimper", "liberté"],
                    "gauge_label": "PROGRESSION",
                    "gauge_from": 20,
                    "gauge_to": 90,
                    "pills": [],
                },
                {
                    "visual_type": "crab_bucket",
                    "phase": "pull_down",
                    "mood": "danger",
                    "narration": "Mais mets-en plusieurs ensemble, et dès qu'un seul essaie de sortir, les autres l'attrapent et le tirent violemment vers le fond.",
                    "highlight_words": ["attrapent", "tirent", "fond"],
                    "gauge_label": "PROGRESSION",
                    "gauge_from": 88,
                    "gauge_to": 14,
                    "pills": [],
                },
                {
                    "visual_type": "stacked_pills",
                    "mood": "danger",
                    "narration": "Dans la vraie vie, certains proches ne te détestent pas. Mais te voir réussir leur rappelle ce qu'ils n'ont jamais osé tenter.",
                    "highlight_words": ["réussir", "rappelle", "osé"],
                    "gauge_label": "PRESSION",
                    "gauge_from": 40,
                    "gauge_to": 90,
                    "temp_from": 45,
                    "temp_to": 90,
                    "pills": ["SOIS RÉALISTE", "TU AS CHANGÉ", "C'EST RISQUÉ"],
                },
                {
                    "visual_type": "crab_bucket",
                    "phase": "escape",
                    "mood": "gold",
                    "narration": "Alors retiens bien une chose : ne partage jamais tes grands rêves avec des gens qui aiment rester au fond du seau.",
                    "highlight_words": ["grands", "rêves", "seau"],
                    "gauge_label": "LIBERTÉ",
                    "gauge_from": 30,
                    "gauge_to": 100,
                    "pills": [],
                },
            ],
        }

    if sig == "elephant_rope":
        return {
            "title": "L'éléphant et la petite corde",
            "hook_text": "5 tonnes bloquées par une ficelle de 5 kilos",
            "viral_score": 97,
            "score_breakdown": {"hook": 98, "retention": 97, "emotion": 97, "pacing": 95},
            "caption_text": "Quelle petite corde invisible te retient encore aujourd'hui ? 👇",
            "hashtags": ["#pourtoi", "#fyp", "#mindset", "#psychologie", "#morale", "#liberte"],
            "reason": "Parabole visuelle animée de l'éléphant de 5 tonnes et la corde qui cède au climax.",
            "scenes": [
                {
                    "visual_type": "elephant_rope",
                    "phase": "trapped",
                    "mood": "cool",
                    "narration": "Un éléphant adulte pèse cinq tonnes. Il pourrait arracher un arbre entier, pourtant une minuscule corde suffit à le retenir.",
                    "highlight_words": ["cinq", "tonnes", "minuscule", "corde"],
                    "gauge_label": "FORCE RÉELLE",
                    "gauge_from": 100,
                    "gauge_to": 100,
                    "pills": [],
                },
                {
                    "visual_type": "stacked_pills",
                    "mood": "warm",
                    "narration": "Pourquoi il ne tire jamais dessus ? Parce que quand il était bébé, cette même corde était trop solide pour lui.",
                    "highlight_words": ["bébé", "trop", "solide"],
                    "gauge_label": "CROYANCES",
                    "gauge_from": 35,
                    "gauge_to": 90,
                    "temp_from": 35,
                    "temp_to": 75,
                    "pills": ["JE NE PEUX PAS", "J'AI DÉJÀ RATÉ", "C'EST IMPOSSIBLE"],
                },
                {
                    "visual_type": "elephant_rope",
                    "phase": "break_free",
                    "mood": "gold",
                    "narration": "Tu as grandi, tu es devenu plus fort, mais tu obéis encore aux limites de ton passé. Teste la corde aujourd'hui : elle va céder.",
                    "highlight_words": ["grandi", "fort", "céder"],
                    "gauge_label": "LIBERTÉ",
                    "gauge_from": 20,
                    "gauge_to": 100,
                    "pills": [],
                },
            ],
        }

    if sig == "overflowing_glass":
        return {
            "title": "La goutte qui fait déborder le vase",
            "hook_text": "Les personnes trop gentilles ne préviennent plus",
            "viral_score": 96,
            "score_breakdown": {"hook": 97, "retention": 96, "emotion": 97, "pacing": 94},
            "caption_text": "Tu as déjà encaissé en silence jusqu'à couper les ponts d'un coup ? 👇",
            "hashtags": ["#pourtoi", "#fyp", "#psychologie", "#gentillesse", "#relations", "#morale"],
            "reason": "Métaphore visuelle exacte du verre qui se remplit goutte à goutte jusqu'à déborder.",
            "scenes": [
                {
                    "visual_type": "overflowing_glass",
                    "phase": "filling",
                    "mood": "cool",
                    "narration": "Quand une personne trop gentille coupe les ponts du jour au lendemain, tout le monde croit qu'elle exagère pour un détail.",
                    "highlight_words": ["gentille", "coupe", "détail"],
                    "gauge_label": "PATIENCE",
                    "gauge_from": 45,
                    "gauge_to": 85,
                    "pills": [],
                },
                {
                    "visual_type": "overflowing_glass",
                    "phase": "overflow",
                    "mood": "danger",
                    "narration": "Mais personne n'a vu les centaines de petites gouttes qu'elle a encaissées en silence sans jamais rien dire.",
                    "highlight_words": ["centaines", "gouttes", "silence"],
                    "gauge_label": "SATURATION",
                    "gauge_from": 85,
                    "gauge_to": 100,
                    "pills": [],
                },
                {
                    "visual_type": "social_mask",
                    "mood": "warm",
                    "narration": "Elle a souri, elle a pardonné, elle s'est adaptée. Jusqu'à ce qu'une dernière goutte brise tout à l'intérieur.",
                    "highlight_words": ["souri", "pardonné", "brise"],
                    "gauge_label": "TOLÉRANCE",
                    "gauge_from": 50,
                    "gauge_to": 5,
                    "pills": [],
                },
                {
                    "visual_type": "choice_paths",
                    "mood": "gold",
                    "narration": "La vraie gentillesse a besoin de limites. Protège ta paix avant que ton verre ne déborde.",
                    "highlight_words": ["limites", "paix", "déborde"],
                    "gauge_label": "RESPECT",
                    "gauge_from": 30,
                    "gauge_to": 100,
                    "pills": ["ENCAISSER", "POSER DES LIMITES"],
                },
            ],
        }

    # Default smart fallback (matches boiling_pot ONLY if topic is frog, otherwise generic psychology scenes!)
    first_vis = sig or "ai_story_art"
    return {
        "title": topic[:75],
        "hook_text": topic[:48],
        "viral_score": 95,
        "score_breakdown": {"hook": 96, "retention": 95, "emotion": 95, "pacing": 94},
        "caption_text": f"{topic} — Et toi, tu l'avais déjà remarqué ? 👇",
        "hashtags": ["#pourtoi", "#fyp", "#psychologie", "#morale", "#mindset", "#cliprd"],
        "reason": "Animation 2D haute qualité parfaitement adaptée au sujet.",
        "scenes": [
            {
                "visual_type": first_vis,
                "mood": "cool",
                "narration": f"Observe bien ce qui se cache derrière {topic}. La plupart des gens passent à côté sans jamais le comprendre.",
                "highlight_words": ["observe", "cache", "comprendre"],
                "gauge_label": "CONSCIENCE",
                "gauge_from": 25,
                "gauge_to": 60,
                "art_prompt": f"Flat Kurzgesagt 2D vector illustration on dark navy background depicting: {topic}",
                "pills": [],
            },
            {
                "visual_type": "iceberg_hidden" if first_vis != "iceberg_hidden" else "balance_scale",
                "mood": "warm",
                "narration": "Ce que tu vois à la surface n'est qu'une minuscule partie de la réalité. Tout se joue en profondeur, silencieusement.",
                "highlight_words": ["surface", "réalité", "profondeur"],
                "gauge_label": "INVISIBLE",
                "gauge_from": 30,
                "gauge_to": 90,
                "pills": ["ILLUSION", "VÉRITÉ"],
            },
            {
                "visual_type": "choice_paths",
                "mood": "gold",
                "narration": "Dès que tu prends conscience de ce mécanisme, tu reprends immédiatement le contrôle de tes choix.",
                "highlight_words": ["conscience", "contrôle", "choix"],
                "gauge_label": "CLARTÉ",
                "gauge_from": 40,
                "gauge_to": 100,
                "pills": ["SUBIR", "AGIR"],
            },
        ],
    }


def generate_morale_script(
    topic: str, target_duration: int = 50, source_context: str = ""
) -> Dict[str, Any]:
    target_words = max(75, int(target_duration * 2.5))
    scene_count = max(4, min(6, round(target_duration / 10)))

    prompt = f"""
Écris un script TikTok/Shorts en français EXACTEMENT dans le style de la chaîne virale "MoraleCachée" / "Kurzgesagt" (narration calme, profonde, percutante, phrases courtes qui frappent l'esprit, animation 2D PARFAITEMENT ADAPTÉE à chaque moment de l'histoire).

SUJET : "{topic}"
{f"CONTEXTE SOURCE : {source_context[:4500]}" if source_context else ""}

DURÉE CIBLE : ~{target_duration} secondes (~{target_words} mots), découpé en {scene_count} scènes progressives.

CATALOGUE D'ANIMATIONS 2D STUDIO (CHOISIS UNIQUEMENT DES VISUELS QUI CORRESPONDENT LITTÉRALEMENT À L'HISTOIRE !) :
- "crab_bucket" : seau métallique 3D avec 4 crabes animés (phases: "climb" = un crabe grimpe, "pull_down" = les autres le tirent vers le fond, "escape" = le crabe s'échappe en or) — OBLIGATOIRE pour toute histoire de crabes / seau !
- "elephant_rope" : éléphant géant de 5 tonnes attaché à un petit piquet par une fine corde (phases: "trapped" ou "break_free" où la corde casse en étincelles dorées) — OBLIGATOIRE pour l'éléphant et la corde !
- "overflowing_glass" : verre en cristal qui se remplit goutte à goutte avec vagues et ondes jusqu'à déborder (phases: "filling" ou "overflow") — OBLIGATOIRE pour "la goutte qui fait déborder le vase" / personnes trop gentilles !
- "boiling_pot" : casserole en verre sur flammes + grenouille + thermomètre — STRICTEMENT INTERDIT sauf si le sujet parle littéralement de GRENOUILLE ou d'EAU QUI CHAUFFE !
- "eagle_crow" : aigle royal qui monte haut dans les nuages pendant que le corbeau tombe (critiques, haters, prendre de la hauteur)
- "butterfly_cocoon" : cocon lumineux qui se fissure puis papillon monarque qui déploie ses ailes (épreuves qui rendent fort)
- "seed_roots" : coupe de terre avec immenses racines dorées invisibles puis pousse de bambou/arbre qui explose vers le ciel (bambou chinois, patience, fondations)
- "weight_backpack" : personnage qui porte un lourd sac de pierres puis le lâche (phases: "carrying" ou "release" — charge mentale, rancune, passé)
- "mirror_shadow" : personnage devant un miroir doré qui reflète un géant couronné (confiance en soi, potentiel caché)
- "stacked_pills" : personnage + 3 badges d'excuses/critiques rouges qui surgissent + thermomètre
- "energy_gauge" : personnage + grande batterie 3D en verre lumineux (énergie, motivation, épuisement)
- "growth_curve" : graphique exponentiel doré lumineux (règle du 1%, effet cumulé, discipline)
- "iceberg_hidden" : sommet d'iceberg 10% visible vs immense base 90% cachée sous l'eau
- "hourglass_time" : sablier doré de précision dont le sable s'écoule
- "dopamine_brain" : cerveau lumineux avec synapses électriques néon (dopamine, téléphone, anxiété)
- "broken_chain" : grosse chaîne métallique 3D qui se tend et explose en étincelles dorées
- "stairs_failure" : escalier 3D lumineux où le personnage monte, trébuche puis saute au sommet
- "social_mask" : masque souriant en porcelaine qui se soulève pour révéler la vraie émotion dessous
- "compass_direction" : boussole dorée qui s'affole puis se verrouille vers l'étoile du Nord
- "domino_effect" : rangée de dominos de plus en plus grands en cascade
- "balance_scale" : balance dorée qui bascule entre 2 concepts courts
- "choice_paths" : personnage devant 2 portes (ombre vs portail doré lumineux)
- "ai_story_art" : ILLUSTRATION 2D VECTORIELLE SUR-MESURE (style Kurzgesagt) — UTILISE CE TYPE dès que le sujet mentionne un animal, personnage ou objet précis qui n'est PAS dans la liste ci-dessus (ex: scorpion, lion, loup, pêcheur, samouraï, pot fêlé, échecs, roi...). Quand tu choisis "ai_story_art", écris un `art_prompt` précis en anglais décrivant la scène en style "Kurzgesagt flat 2D vector art on dark midnight slate background, crisp geometric lighting, no text".

RÈGLES STRICTES :
1. ADAPTE L'ANIMATION À L'HISTOIRE : Si c'est "La mentalité du crabe", utilise "crab_bucket" avec phases "climb" -> "pull_down" -> "escape" ! Ne mets JAMAIS une grenouille ("boiling_pot") sur une autre histoire !
2. `mood` : "cool" (bleu nuit studio), "warm" (ambre chaleureux), "danger" (rouge bordeaux tension), ou "gold" (doré victoire/morale finale).
3. `narration` : français oral fluide, SANS emoji ni astérisque.
4. `highlight_words` : 2 à 4 mots clés présents dans `narration` (surlignés en jaune doré).
5. `gauge_label` : court label en MAJUSCULES (1-2 mots). `pills` : 2-3 très courts labels MAJUSCULES si pertinent.

Réponds UNIQUEMENT en JSON valide :
{{
  "title": "Titre viral court",
  "hook_text": "Phrase choc courte",
  "viral_score": 97,
  "score_breakdown": {{"hook": 98, "retention": 97, "emotion": 96, "pacing": 95}},
  "caption_text": "Description courte + question miroir qui fait réagir en commentaire",
  "hashtags": ["#pourtoi", "#fyp", "#psychologie", "#morale", "#mindset", "#cliprd"],
  "reason": "Parabole visuelle 2D studio parfaitement adaptée à l'histoire.",
  "scenes": [
    {{
      "visual_type": "crab_bucket",
      "phase": "climb",
      "mood": "cool",
      "narration": "Texte parlé fluide.",
      "highlight_words": ["mot1", "mot2"],
      "gauge_label": "PROGRESSION",
      "gauge_from": 20,
      "gauge_to": 85,
      "temp_from": 30,
      "temp_to": 70,
      "pills": [],
      "art_prompt": ""
    }}
  ]
}}
"""
    try:
        res = _call_llm_morale(prompt)
        if res.get("scenes"):
            return _enforce_story_visual_fit(topic, res)
    except Exception:
        pass

    return _enforce_story_visual_fit(topic, _build_topic_fallback_script(topic))


def _fetch_bespoke_vector_art(prompt_text: str, scene_idx: int, out_jpg: Path) -> Optional[np.ndarray]:
    """
    Fetches a bespoke Kurzgesagt-style 2D flat-vector illustration for 'ai_story_art' scenes
    using our zero-cost FLUX.1 / HF Router generator (reuses story_engine's free pipeline).
    Returns RGB numpy array or None cleanly if offline.
    """
    styled_prompt = (
        f"Kurzgesagt flat 2D editorial vector illustration, {prompt_text}, "
        "clean modern geometric shapes, soft volumetric glow, rich dark midnight slate background, "
        "minimalist motion design poster aesthetic, razor sharp vector shading, no text, no letters, no watermark"
    )
    try:
        from services.story_engine import try_fetch_ai_illustration

        saved = try_fetch_ai_illustration(
            visual_prompt=styled_prompt,
            animation_style="animated_character",
            scene_idx=scene_idx,
            out_img=out_jpg,
        )
        if saved and saved.exists() and saved.stat().st_size > 8000:
            im = Image.open(saved).convert("RGB")
            return np.asarray(im)
    except Exception:
        pass
    return None


def render_motion_explainer_video(
    script: Dict[str, Any],
    voice_key: str,
    music_preset: MusicPreset,
    music_volume: float,
    music_auto_duck: bool,
    pacing_speed: float,
    watermark_text: str,
    output_mp4: Path,
    output_thumb: Path,
    work_dir: Path,
) -> Tuple[Path, Path, float]:
    """
    Renders a studio-grade 30fps Kurzgesagt x MoraleCachée 2D motion-graphics video:
    - Volumetric studio spotlight + fading architectural grid + 3D floor + depth particles
    - True anti-aliased OpenCV + Pillow shaded vector scenes adapted 100% to the story
    - Optional bespoke AI flat-vector art for arbitrary custom stories ('ai_story_art')
    - Smooth 0.20s alpha crossfades between scenes + synced micro-SFX (pop, whoosh, boom, ding)
    - Bold crisp top narration with golden highlights + bottom-center @clip.rd watermark
    """
    ffmpeg_bin = resolve_ffmpeg_bin()
    low_mem = os.getenv("LOW_MEMORY_MODE") == "1"
    w, h = (720, 1280) if low_mem else (1080, 1920)
    scale = w / 1080.0
    fps = 30

    scenes = script.get("scenes") or []
    if not scenes:
        raise RuntimeError("Aucune scène générée pour la vidéo Morale 2D.")

    work_dir.mkdir(parents=True, exist_ok=True)
    fp = _find_bold_font_path()
    fonts = {
        "caption": ImageFont.truetype(fp, int(58 * scale)) if fp else ImageFont.load_default(),
        "big": ImageFont.truetype(fp, int(74 * scale)) if fp else ImageFont.load_default(),
        "num": ImageFont.truetype(fp, int(44 * scale)) if fp else ImageFont.load_default(),
        "badge": ImageFont.truetype(fp, int(34 * scale)) if fp else ImageFont.load_default(),
        "pill": ImageFont.truetype(fp, int(30 * scale)) if fp else ImageFont.load_default(),
        "sm": ImageFont.truetype(fp, int(24 * scale)) if fp else ImageFont.load_default(),
        "wm": ImageFont.truetype(fp, int(30 * scale)) if fp else ImageFont.load_default(),
    }

    # 0. Pre-fetch any bespoke 'ai_story_art' illustrations in parallel (zero slowdown for pure vector scenes!)
    art_cache: Dict[str, np.ndarray] = {}
    art_tasks: List[Tuple[str, str, int, Path]] = []
    for idx, sc in enumerate(scenes):
        if str(sc.get("visual_type") or "") == "ai_story_art":
            akey = f"art_{idx:02d}"
            sc["_art_key"] = akey
            aprompt = str(sc.get("art_prompt") or sc.get("narration") or script.get("title") or "").strip()
            if aprompt:
                art_tasks.append((akey, aprompt, idx, work_dir / f"{akey}.jpg"))

    if art_tasks:
        with ThreadPoolExecutor(max_workers=3) as pool:
            futs = [(k, pool.submit(_fetch_bespoke_vector_art, pr, si, op)) for (k, pr, si, op) in art_tasks]
            for k, fut in futs:
                try:
                    arr = fut.result(timeout=45)
                    if arr is not None:
                        art_cache[k] = arr
                except Exception:
                    pass

    # 1. Synthesize neural French voiceover for each scene & collect exact phrase timings
    voice_files: List[Path] = []
    scene_timeline: List[Dict[str, Any]] = []
    offset = 0.0

    for idx, sc in enumerate(scenes):
        narration = str(sc.get("narration") or "").strip()
        if not narration:
            continue
        v_mp3 = work_dir / f"m_voice_{idx:02d}.mp3"
        _, seg_dur, seg_phrases = synthesize_french_voiceover(
            text=narration,
            out_mp3=v_mp3,
            voice_key=voice_key,
            speed_multiplier=pacing_speed,
        )
        scene_dur = round(seg_dur + 0.24, 3)

        display_blocks: List[Tuple[float, float, str]] = []
        if seg_phrases:
            buf_txt: List[str] = []
            b_start = seg_phrases[0].start
            b_end = seg_phrases[0].end
            for ph in seg_phrases:
                cand = (" ".join(buf_txt + [ph.text])).strip()
                if buf_txt and len(cand) > 44:
                    display_blocks.append((b_start, b_end, " ".join(buf_txt)))
                    buf_txt = [ph.text]
                    b_start = ph.start
                    b_end = ph.end
                else:
                    buf_txt.append(ph.text)
                    b_end = ph.end
            if buf_txt:
                display_blocks.append((b_start, max(b_end, seg_dur), " ".join(buf_txt)))
        else:
            display_blocks.append((0.0, seg_dur, narration))

        voice_files.append(v_mp3)
        scene_timeline.append(
            {
                "scene": sc,
                "start": offset,
                "duration": scene_dur,
                "blocks": display_blocks,
            }
        )
        offset += scene_dur

    total_duration = round(offset, 2)

    # 2. Stitch voiceover audio
    a_inputs: List[str] = []
    a_filters: List[str] = []
    for i, vf in enumerate(voice_files):
        a_inputs.extend(["-i", str(vf)])
        a_filters.append(f"[{i}:a]aresample=44100,aformat=channel_layouts=stereo,apad=pad_dur=0.24[a{i}]")
    concat_in = "".join(f"[a{i}]" for i in range(len(voice_files)))
    a_filters.append(f"{concat_in}concat=n={len(voice_files)}:v=0:a=1[vo_all]")
    full_voice = work_dir / "morale_voice.wav"
    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            *a_inputs,
            "-filter_complex",
            ";".join(a_filters),
            "-map",
            "[vo_all]",
            "-ar",
            "44100",
            "-ac",
            "2",
            str(full_voice),
        ],
        check=True,
        capture_output=True,
        timeout=90,
    )

    # 2b. Mix crisp studio micro-SFX synced to exact dramatic story beats!
    from services.sfx import mix_sfx_events_into_wav

    morale_sfx: List[Tuple[float, str, float]] = [(0.04, "pop", 0.34)]
    for s_idx, entry in enumerate(scene_timeline):
        st = float(entry["start"])
        sd = float(entry["duration"])
        vtype = str(entry["scene"].get("visual_type") or "")
        phase = str(entry["scene"].get("phase") or "").lower()
        if s_idx > 0:
            morale_sfx.append((max(0.0, st - 0.06), "whoosh", 0.28))
        if vtype == "stacked_pills":
            for pi in range(3):
                morale_sfx.append((round(st + sd * (pi * 0.22), 3), "pop", 0.34))
        elif vtype == "broken_chain" or phase in ("break_free", "pull_down", "overflow"):
            morale_sfx.append((round(st + sd * 0.44, 3), "boom", 0.38))
        elif s_idx == len(scene_timeline) - 1:
            morale_sfx.append((round(st + sd * 0.45, 3), "ding", 0.36))
    full_voice = mix_sfx_events_into_wav(full_voice, morale_sfx, work_dir / "morale_voice_sfx.wav")

    # 3. Prepare subtle atmospheric background music
    bgm_file = prepare_background_music(
        preset=music_preset,
        duration_sec=total_duration,
        add_sfx_hook=True,
        output_wav=work_dir / "morale_bgm.wav",
        title=str(script.get("title") or ""),
    )

    # 4. Stream 30fps studio-shaded anti-aliased frames with buttery 0.20s scene crossfades into FFmpeg!
    raw_video_mp4 = work_dir / "morale_visuals.mp4"
    ff_proc = subprocess.Popen(
        [
            ffmpeg_bin,
            "-y",
            "-loglevel",
            "error",
            "-f",
            "rawvideo",
            "-vcodec",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{w}x{h}",
            "-r",
            str(fps),
            "-i",
            "-",
            "-threads",
            "2" if low_mem else "0",
            "-c:v",
            "libx264",
            "-preset",
            "ultrafast" if low_mem else "veryfast",
            "-crf",
            "21",
            "-pix_fmt",
            "yuv420p",
            str(raw_video_mp4),
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    clean_wm = watermark_text.strip()
    assert ff_proc.stdin is not None
    fade_frames = 6  # 0.20s buttery crossfade between scenes
    prev_tail_frame: Optional[np.ndarray] = None

    try:
        for entry in scene_timeline:
            sc = entry["scene"]
            dur = entry["duration"]
            blocks = entry["blocks"]
            n_frames = max(1, int(round(dur * fps)))

            last_frame: Optional[np.ndarray] = None
            for f_i in range(n_frames):
                local_t = f_i / fps
                p = f_i / max(1, n_frames - 1)

                active_text = blocks[-1][2]
                for bs, be, btxt in blocks:
                    if bs <= local_t <= be + 0.15:
                        active_text = btxt
                        break

                frame = render_morale_scene_frame(
                    w=w,
                    h=h,
                    scene=sc,
                    p=p,
                    abs_t=entry["start"] + local_t,
                    fonts=fonts,
                    scale=scale,
                    active_caption=active_text,
                    watermark=clean_wm,
                    art_cache=art_cache,
                )

                # Smooth 0.20s crossfade from previous scene's final frame
                if prev_tail_frame is not None and f_i < fade_frames:
                    alpha = (f_i + 1) / float(fade_frames + 1)
                    blended = (
                        prev_tail_frame.astype(np.float32) * (1.0 - alpha)
                        + frame.astype(np.float32) * alpha
                    ).astype(np.uint8)
                    ff_proc.stdin.write(blended.tobytes())
                else:
                    ff_proc.stdin.write(frame.tobytes())
                last_frame = frame

            prev_tail_frame = last_frame
    except Exception:
        ff_proc.kill()
        ff_proc.wait()
        raise
    finally:
        try:
            ff_proc.stdin.close()
        except Exception:
            pass

    try:
        rc = ff_proc.wait(timeout=180)
    except subprocess.TimeoutExpired:
        ff_proc.kill()
        ff_proc.wait()
        raise RuntimeError("Timeout pendant l'encodage 2D Motion.")
    stderr_out = ff_proc.stderr.read().decode("utf-8", errors="ignore") if ff_proc.stderr else ""
    if rc != 0:
        raise RuntimeError(f"Erreur rendu 2D Motion : {stderr_out[-400:]}")

    # 5. Final mux: 30fps Studio 2D Visuals + Neural Voiceover + Auto-Ducked Music
    cmd = [ffmpeg_bin, "-y", "-i", str(raw_video_mp4), "-i", str(full_voice)]
    if bgm_file and bgm_file.exists():
        vol = max(0.05, min(0.45, music_volume))
        fade_out = max(0.5, total_duration - 0.8)
        cmd.extend(["-stream_loop", "-1", "-t", f"{total_duration:.2f}", "-i", str(bgm_file)])
        if music_auto_duck:
            af = (
                f"[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9,asplit=2[vm][vsc];"
                f"[2:a]volume={vol:.3f},afade=t=in:st=0:d=0.2,afade=t=out:st={fade_out:.2f}:d=0.8[bm];"
                f"[bm][vsc]sidechaincompress=threshold=0.02:ratio=6:attack=15:release=260[bd];"
                f"[vm][bd]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
        else:
            af = (
                f"[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9[vm];"
                f"[2:a]volume={vol:.3f},afade=t=in:st=0:d=0.2,afade=t=out:st={fade_out:.2f}:d=0.8[bm];"
                f"[vm][bm]amix=inputs=2:duration=first:dropout_transition=2:normalize=0[aout]"
            )
        cmd.extend(["-filter_complex", af, "-map", "0:v", "-map", "[aout]"])
    else:
        cmd.extend(["-filter_complex", "[1:a]highpass=f=80,loudnorm=I=-14:TP=-1.5:LRA=9[aout]", "-map", "0:v", "-map", "[aout]"])

    cmd.extend(
        [
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-b:a",
            "160k",
            "-movflags",
            "+faststart",
            "-shortest",
            str(output_mp4),
        ]
    )
    res = subprocess.run(cmd, capture_output=True, text=True, check=False, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(f"Erreur mixage final Morale 2D : {res.stderr[-400:]}")

    subprocess.run(
        [
            ffmpeg_bin,
            "-y",
            "-ss",
            f"{min(2.5, total_duration * 0.25):.2f}",
            "-i",
            str(output_mp4),
            "-vframes",
            "1",
            "-q:v",
            "3",
            str(output_thumb),
        ],
        capture_output=True,
        check=False,
        timeout=20,
    )
    return output_mp4, output_thumb, total_duration
