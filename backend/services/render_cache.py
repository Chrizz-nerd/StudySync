"""Private slide checkpoints. Only publish metadata after its media file is complete."""
from functools import lru_cache
import hashlib
import json
import math
from pathlib import Path

import numpy as np
import soundfile as sf

from services.usage import ServiceError


def write_json(path, data):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, allow_nan=False), encoding="utf8")
    tmp.replace(path)


def read_json(path):
    try:
        return json.loads(path.read_bytes())
    except (OSError, ValueError, RecursionError):
        return None


@lru_cache(maxsize=128)
def _digest(path, stamp, size):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def digest(path):
    info = path.stat()
    return _digest(path, info.st_mtime_ns, info.st_size)


def _legacy_durations(audio, count):
    """Old WAVs have exactly 400 ms of zero PCM appended to each spoken step."""
    samples, rate = sf.read(audio, dtype="int16")
    if rate != 24000 or samples.ndim != 1:
        return None
    spoken = np.flatnonzero(samples)
    gaps = np.diff(np.append(spoken, len(samples))) - 1
    ends = spoken[gaps == 9600] + 9601
    if len(ends) != count or not count or ends[-1] != len(samples) or np.any(gaps > 9600):
        return None
    return (np.diff(np.insert(ends, 0, 0)) / rate).tolist()


class Chapter:
    def __init__(self, job: Path, index, lesson, voice, figures=None):
        self.audio = job / "audio" / f"slide_{index}_female.wav"
        self.visual = job / "analysis" / f"slide_{index}.png"
        self.figures = list(figures) if (not self.visual.is_file() and figures) else []
        self.clip = job / "videos" / "chapters" / f"chapter_{index:03}.mp4"
        self.meta = self.clip.with_suffix(".json")
        self.count = len(lesson.steps)
        self.lesson = hashlib.sha256(lesson.model_dump_json(exclude={"visual_query"}).encode()).hexdigest()
        self.voice = voice
        self.data = read_json(self.meta)

    def restore_audio(self):
        if not self.audio.is_file():
            return None
        try:
            if not self.meta.exists() and self.audio.stat().st_mtime_ns >= self.visual.with_suffix(".json").stat().st_mtime_ns:
                durations = _legacy_durations(self.audio, self.count)
                if durations:
                    self.save_audio(durations)
            d = self.data
            if not isinstance(d, dict) or d.get("lesson") != self.lesson or d.get("voice") != self.voice:
                return None
            times = d["durations"]
            if (not isinstance(times, list) or len(times) != self.count
                    or not all(math.isfinite(t) and t > 0 for t in times)
                    or d["wav"] != digest(self.audio)):
                return None
            info = sf.info(self.audio)
            if info.channels != 1 or info.samplerate != 24000 or abs(info.duration - sum(times)) > .001:
                return None
            return self.audio, times
        except (KeyError, TypeError, ValueError, OverflowError, OSError, sf.SoundFileError):
            return None

    def save_audio(self, durations):
        self.data = dict(lesson=self.lesson, voice=self.voice, durations=durations, wav=digest(self.audio))
        write_json(self.meta, self.data)

    def encode(self, lesson, durations):
        from services.notes_video import encode_chapter_video
        if self.visual.is_file():
            visual_sig = digest(self.visual)
            visual_arg = self.visual
        elif self.figures:
            valid = [f for f in self.figures if Path(getattr(f, "path", f)).is_file()]
            visual_sig = [
                {"p": Path(getattr(f, "path", f)).name, "h": digest(Path(getattr(f, "path", f))), "c": getattr(f, "credit", "")}
                for f in valid
            ] or None
            visual_arg = valid if valid else self.visual
        else:
            visual_sig = None
            visual_arg = self.visual
        if (self.clip.is_file() and self.data.get("visual") == visual_sig
                and self.data.get("clip") == digest(self.clip)):
            return self.clip
        encode_chapter_video(lesson, durations, visual_arg, self.clip)
        self.data.update(visual=visual_sig, clip=digest(self.clip))
        write_json(self.meta, self.data)
        return self.clip


def verified_timeline(job, count, progress):
    """Check each chapter and both output files before offering playback or downloads."""
    video = job / "videos" / "lesson.mp4"
    path = video.with_suffix(".json")
    timeline = read_json(path)
    invalid = ServiceError("The saved video or timeline is damaged. Resume to rebuild it.", 409)
    try:
        if not count or not isinstance(timeline, list) or not timeline:
            raise invalid
        slide, step, start = 0, -1, -1
        for item in timeline:
            n, i, t = item["slide"], item["step"], item["start"]
            if (type(n) is not int or type(i) is not int or type(t) not in (int, float)
                    or not math.isfinite(t) or t <= start or (not slide and t != 0)
                    or not isinstance(item["text"], str) or not isinstance(item["heading"], str)
                    or (n, i) not in ((slide, step + 1), (slide + 1, 0)) or n < 1):
                raise invalid
            slide, step, start = n, i, t
        if slide != count:
            raise invalid
        with video.open("rb") as f:
            if f.read(12)[4:8] != b"ftyp":
                raise invalid
        for name, file in (("video_hash", video), ("timeline_hash", path)):
            if name in progress and progress[name] != digest(file):
                raise invalid
    except (TypeError, ValueError, OverflowError, KeyError, OSError):
        raise invalid from None
    return timeline
