import os
from pathlib import Path

from dotenv import dotenv_values

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DATA_DIR = Path(os.getenv("STUDYSYNC_DATA_DIR", BASE_DIR / ".data")).resolve()
JOBS_DIR = DATA_DIR / "jobs"

# Do not export the OpenRouter secret to media tools or other child processes.
_local = dotenv_values(BASE_DIR / ".env", interpolate=False)
def setting(name, default=""):
    return (os.environ.get(name, _local.get(name)) or default).strip()

AI_PROVIDER = setting("STUDYSYNC_AI_PROVIDER", "openrouter").lower()
GEMINI_API_KEY = setting("GEMINI_API_KEY")
GEMINI_MODEL = setting("GEMINI_MODEL", "gemini-3.5-flash-lite")
GEMINI_THINKING_LEVEL = setting("GEMINI_THINKING_LEVEL").lower()
TTS_PROVIDER = setting("STUDYSYNC_TTS_PROVIDER", "piper").lower()
PIPER_VOICE = setting("PIPER_VOICE", "en_US-lessac-medium")
GEMINI_TTS_MODEL = setting("GEMINI_TTS_MODEL", "gemini-3.8-flash-lite-tts")
GEMINI_TTS_VOICE = setting("GEMINI_TTS_VOICE", "Kore")
OLLAMA_VISION_MODEL = setting("OLLAMA_VISION_MODEL", "qwen3-vl:4b")
NVIDIA_API_KEY = setting("NVIDIA_API_KEY")
NVIDIA_VISUALS = setting("STUDYSYNC_NVIDIA_VISUALS") == "1"
WEB_FIGURES = setting("STUDYSYNC_WEB_FIGURES", "1") == "1"
OPENROUTER_API_KEY = setting("OPENROUTER_API_KEY")
OPENROUTER_MODEL = setting("OPENROUTER_MODEL", "google/gemma-4-31b-it:free")
SOFFICE = setting("SOFFICE_PATH")
PERSONAL_MODE = setting("STUDYSYNC_PERSONAL_MODE", "0") == "1"


def _clamped_int(name, default, minimum, maximum):
    try:
        value = int(setting(name, str(default)))
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


RENDER_CONCURRENCY = _clamped_int("STUDYSYNC_RENDER_CONCURRENCY", 4, 1, 6)
GEMINI_RPM = _clamped_int("STUDYSYNC_GEMINI_RPM", 13, 0, 1000)
GEMINI_BATCH_SIZE = _clamped_int("STUDYSYNC_GEMINI_BATCH_SIZE", 2, 1, 3)
TTS_CONCURRENCY = _clamped_int("STUDYSYNC_TTS_CONCURRENCY", 3, 1, 10)
VIDEO_CONCURRENCY = _clamped_int("STUDYSYNC_VIDEO_CONCURRENCY", 2, 1, 4)
MAX_UPLOAD = 20 * 1024 * 1024
MAX_SLIDES = 20
DAILY_UPLOADS = 1
DAILY_CHATS = 5
DAILY_AI_CALLS = 30
