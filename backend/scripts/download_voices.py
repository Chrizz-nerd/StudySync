"""Fetch local Piper and Kokoro voice assets on first setup."""
from pathlib import Path
import hashlib
import shutil
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1] / ".models"
PIPER_DIR = ROOT / "piper"
DEFAULT_PIPER_VOICE = "en_US-lessac-medium"
URL = "https://github.com/thewh1teagle/kokoro-onnx/releases/download/model-files-v1.0/"
ASSETS = {
    "kokoro-v1.0.int8.onnx": "6e742170d309016e5891a994e1ce1559c702a2ccd0075e67ef7157974f6406cb",
    "voices-v1.0.bin": "bca610b8308e8d99f32e6fe4197e7ec01679264efed0cac9140fe9c29f1fbf7d",
}


def digest(path):
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()


def piper_model_paths(voice: str = DEFAULT_PIPER_VOICE):
    name = (voice or DEFAULT_PIPER_VOICE).strip()
    model = PIPER_DIR / f"{name}.onnx"
    cfg = PIPER_DIR / f"{name}.onnx.json"
    return model, cfg


def ensure_piper_voice(voice: str = DEFAULT_PIPER_VOICE):
    model, cfg = piper_model_paths(voice)
    if model.is_file() and cfg.is_file():
        return model
    PIPER_DIR.mkdir(parents=True, exist_ok=True)
    from piper_tts.download_voices import download_voice
    download_voice(voice, PIPER_DIR)
    return model


if __name__ == "__main__":
    ROOT.mkdir(exist_ok=True)
    ensure_piper_voice(DEFAULT_PIPER_VOICE)
    print(f"Verified Piper voice {DEFAULT_PIPER_VOICE}")
    for name, expected in ASSETS.items():
        target = ROOT / name
        if not target.is_file() or digest(target) != expected:
            temp = target.with_suffix(".part")
            with urlopen(URL + name, timeout=120) as response, temp.open("wb") as output:
                shutil.copyfileobj(response, output)
            if digest(temp) != expected:
                raise ValueError(f"Checksum mismatch for {name}")
            temp.replace(target)
        print(f"Verified {name}")
