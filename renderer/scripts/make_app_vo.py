"""Narration for the iOS + Android app launch video. Writes public/app-vo/*.mp3 + durations.json.

One line per scene of AppLaunch.tsx. Run from backend/ (uses its ElevenLabs client and .env), then
run make_app_music.py, which lays the scenes out on bar lines from these durations:
    cd backend && PYTHONPATH=. .venv/Scripts/python ../renderer/scripts/make_app_vo.py
Name scenes to redo only those lines and keep the other clips: ... make_app_vo.py outro
"""

import json
import sys
import uuid
from pathlib import Path

from app.services import tts

OUT = Path(__file__).resolve().parents[1] / "public" / "app-vo"
OUT.mkdir(parents=True, exist_ok=True)

VOICE = "Titan"  # deep and bold; the lines are short so it can lean into them
LINES = {
    "intro": "What if everything you ever wrote... was a universe? Notestack A.I. Now on iOS and Android.",
    "constellation": "Mind Constellations. Your ideas, charted as stars. Tap one, and remember what you knew.",
    "video": "One post becomes a video, in our own Blog to Video style. Every scene, yours to change.",
    "voices": "Then give it a voice. ElevenLabs voices, or a clone of your own.",
    "grounded": "And nothing is invented. Every answer points to the exact lines you wrote.",
    "space": "Reports. Infographics. Quizzes. Every one of them, space themed.",
    "outro": "Notestack A.I. Your knowledge, in orbit. Download it today, at notestack dot A.I.",
}

voice_id = next(v["voice_id"] for v in tts.list_voices() if v["name"].startswith(VOICE))
# Low stability and high style for drive and a little mystery; brisk.
vs = tts.VoiceSettings(stability=0.32, similarity_boost=0.8, style=0.6, speed=1.12)
ws = uuid.UUID(int=0)
keys = list(LINES)
only = sys.argv[1:]
durations = json.loads((OUT / "durations.json").read_text()) if only else {}
for i, key in enumerate(keys):
    if only and key not in only:
        continue
    prev_text = LINES[keys[i - 1]] if i else None
    next_text = LINES[keys[i + 1]] if i + 1 < len(keys) else None
    clip = tts.synthesize(ws, LINES[key], voice_id, vs, prev_text, next_text)
    (OUT / f"{key}.mp3").write_bytes(clip)
    durations[key] = round(tts.mp3_seconds(clip), 2)
(OUT / "durations.json").write_text(json.dumps(durations, indent=2))
print(json.dumps(durations))
