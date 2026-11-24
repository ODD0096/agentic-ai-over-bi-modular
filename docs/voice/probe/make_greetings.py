"""The spoken greeting of a call, one file per agent name and voice (owner, 22 Nov 2026: "she doesn't greet me").

The page plays it at the start of a call through the session's player; it is not asked of the speech server, whose
turn handling cancels the next answer after a response started outside a turn (speech-to-speech 1.1.0). Run with the
speech-to-speech venv:  ~/tools/voice-s2s/.venv/bin/python docs/voice/probe/make_greetings.py bf_isabella
"""

import sys
from pathlib import Path

import numpy as np
import soundfile as sf
from mlx_audio.tts.utils import load_model

NAMES = ["Khalid", "Rashid", "Faisal", "Youssef", "Omar", "Noura", "Mariam", "Aisha", "Nour", "Salma"]
voice = sys.argv[1] if len(sys.argv) > 1 else "bf_isabella"
out = Path(__file__).resolve().parents[3] / "frontend" / "public" / "voice" / "greetings" / voice
out.mkdir(parents=True, exist_ok=True)
model = load_model("mlx-community/Kokoro-82M-bf16")


def say(text: str, file: str) -> None:
    audio = np.concatenate([np.array(r.audio) for r in model.generate(text=text, voice=voice, lang_code=voice[0], speed=1.0)])
    sf.write(out / file, audio, 24000, subtype="PCM_16")
    print(file, round(len(audio) / 24000, 2), "s")


say("Hi. What would you like to know?", "default.wav")
for name in NAMES:
    say(f"Hi, I'm {name}. What would you like to know?", f"{name.lower()}.wav")
