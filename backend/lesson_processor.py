"""Process one private deck while the render lock is held."""
import asyncio
from functools import lru_cache
import logging
from pathlib import Path
import threading
import traceback

import httpx
import numpy as np
import soundfile as sf

import config
from scripts.download_voices import ROOT, ASSETS, piper_model_paths
from narration import prepare_script, prepare_scripts_batch, save_narration, slide_texts
from services import ai_provider, slide_figures, web_figures
from services.render_cache import Chapter, digest, verified_timeline, write_json
from services.usage import IncompleteLesson, ServiceError
from services.vision_analyzer import cached_lesson


@lru_cache(maxsize=1)
def local_voice():
    from kokoro_onnx import Kokoro
    return Kokoro(str(ROOT / "kokoro-v1.0.int8.onnx"), str(ROOT / "voices-v1.0.bin"))


def check_voices():
    if not all((ROOT / name).is_file() for name in ASSETS):
        raise ServiceError("The server is missing the Kokoro voice files. Run backend/scripts/download_voices.py.", 503)


_PIPER_TLS = threading.local()


def check_piper_voice():
    model, cfg = piper_model_paths(getattr(config, "PIPER_VOICE", "en_US-lessac-medium"))
    if not (model.is_file() and cfg.is_file()):
        raise ServiceError("The server is missing the Piper voice files. Run backend/scripts/download_voices.py.", 503)
    return model, cfg


def local_piper_voice():
    model, cfg = check_piper_voice()
    key = str(model)
    if getattr(_PIPER_TLS, "key", None) != key:
        from piper_tts import PiperVoice
        _PIPER_TLS.voice = PiperVoice.load(model, cfg)
        _PIPER_TLS.key = key
    return _PIPER_TLS.voice


def _resample_pcm16(samples: np.ndarray, src_rate: int, dst_rate: int = 24000) -> np.ndarray:
    if src_rate == dst_rate or not len(samples):
        return np.ascontiguousarray(samples, dtype=np.int16)
    dst_len = max(1, int(round(len(samples) * dst_rate / src_rate)))
    x_old = np.linspace(0.0, 1.0, len(samples), endpoint=False)
    x_new = np.linspace(0.0, 1.0, dst_len, endpoint=False)
    out = np.interp(x_new, x_old, samples.astype(np.float32))
    return np.clip(np.rint(out), -32768, 32767).astype(np.int16)


def write_audio_piper(job, index, lesson):
    """Synthesize one chapter locally with Piper ONNX (resampled cleanly to 24 kHz mono PCM)."""
    voice = local_piper_voice()
    audio = job / "audio" / f"slide_{index}_female.wav"
    pieces = [step.narration for step in lesson.steps]
    if not pieces:
        raise ServiceError("The lesson has no narration steps.")
    durations = []
    partial = audio.with_suffix(".partial.wav")
    with sf.SoundFile(partial, mode="w", samplerate=24000, channels=1, subtype="PCM_16") as track:
        for piece in pieces:
            chunks = list(voice.synthesize(piece))
            if not chunks:
                raise ServiceError("Voice synthesis returned invalid audio.")
            src_rate = chunks[0].sample_rate
            pcm = np.concatenate([c.audio_int16_array for c in chunks])
            if not len(pcm):
                raise ServiceError("Voice synthesis returned invalid audio.")
            samples = _resample_pcm16(pcm, src_rate, track.samplerate)
            pause = np.zeros(int(track.samplerate * 0.4), dtype=np.int16)
            track.write(samples)
            track.write(pause)
            durations.append((len(samples) + len(pause)) / track.samplerate)
    partial.replace(audio)
    return audio, durations


def write_audio(job, index, lesson):
    check_voices()
    audio = job / "audio" / f"slide_{index}_female.wav"
    pieces = [step.narration for step in lesson.steps]
    voice = "af_heart"
    durations = []
    partial = audio.with_suffix(".partial.wav")
    with sf.SoundFile(partial, mode="w", samplerate=24000, channels=1) as track:
        for piece in pieces:
            samples, rate = local_voice().create(piece, voice=voice, speed=1.0, lang="en-us")
            if not len(samples) or rate != track.samplerate:
                raise ServiceError("Voice synthesis returned invalid audio.")
            pause = np.zeros(int(rate * 0.4), dtype=np.float32)
            track.write(samples)
            track.write(pause)
            durations.append((len(samples) + len(pause)) / rate)
    partial.replace(audio)
    return audio, durations


async def write_audio_gemini(job, index, lesson, tts_gate, session):
    """Synthesize every step of one slide concurrently via Gemini TTS and assemble its 24 kHz WAV."""
    audio = job / "audio" / f"slide_{index}_female.wav"
    pieces = [step.narration for step in lesson.steps]
    if not pieces:
        raise ServiceError("The lesson has no narration steps.")

    async def synth_piece(text):
        async with tts_gate:
            return await ai_provider.synthesize_speech(text, session=session)

    clips = await asyncio.gather(*(synth_piece(piece) for piece in pieces))
    durations = []
    partial = audio.with_suffix(".partial.wav")
    with sf.SoundFile(partial, mode="w", samplerate=24000, channels=1, subtype="PCM_16") as track:
        for samples, rate in clips:
            if not len(samples) or rate != track.samplerate:
                raise ServiceError("Voice synthesis returned invalid audio.")
            pause = np.zeros(int(rate * 0.4), dtype=np.int16)
            track.write(samples)
            track.write(pause)
            durations.append((len(samples) + len(pause)) / rate)
    partial.replace(audio)
    return audio, durations


def compile_video(lessons, tracks, target, chapter_videos=None):
    from services.notes_video import encode_lesson
    encode_lesson(lessons, tracks, target, chapter_videos=chapter_videos)


_DEFAULT_PREPARE_SCRIPT = prepare_script
_DEFAULT_WRITE_AUDIO = write_audio
_DEFAULT_COMPILE_VIDEO = compile_video


def set_status(job, status, error=None, **details):
    write_json(job / "status.json", dict(status=status, error=error, **details))


def render_concurrency():
    # Local Ollama and the NVIDIA+Ollama hybrid share CPU-only local inference.
    if config.AI_PROVIDER in {"ollama", "nvidia"}:
        return 1
    return max(1, int(getattr(config, "RENDER_CONCURRENCY", 4)))


def tts_concurrency():
    mode = ai_provider.tts_provider()
    if mode == "kokoro":
        return 1
    if mode == "piper":
        return min(4, max(1, int(getattr(config, "TTS_CONCURRENCY", 3))))
    return max(1, int(getattr(config, "TTS_CONCURRENCY", 6)))


def video_concurrency():
    return max(1, int(getattr(config, "VIDEO_CONCURRENCY", 2)))


def gemini_batch_size():
    if config.AI_PROVIDER != "gemini":
        return 1
    return max(1, min(3, int(getattr(config, "GEMINI_BATCH_SIZE", 2))))


async def render(source: Path, count: int):
    job = source.parent
    (job / "audio").mkdir(exist_ok=True)
    (job / "videos").mkdir(exist_ok=True)
    texts = slide_texts(source)

    def slide_args(i: int):
        text = texts[i - 1] if i <= len(texts) else ""
        before = texts[i - 2][-1400:] if 1 < i <= len(texts) else ""
        after = texts[i][:850] if i < len(texts) else ""
        return text, f"Previous page ending: {before}\nNext page opening: {after}"

    if count < 1:
        return

    # Process slide 1 script first so provider auth/quota errors fail fast.
    first = await prepare_script(job, 1, *slide_args(1))

    tts_mode = ai_provider.tts_provider()
    audio_unpatched = (write_audio is _DEFAULT_WRITE_AUDIO)
    use_gemini_tts = (tts_mode == "gemini" and audio_unpatched)
    use_piper_tts = (tts_mode == "piper" and audio_unpatched)
    pipeline_video = (compile_video is _DEFAULT_COMPILE_VIDEO)
    deck_figures = {}
    if pipeline_video:
        (job / "videos" / "chapters").mkdir(exist_ok=True)
        # Step 1: Extract real slide figures serially via PDFium before chapter workers start.
        deck_figures = await asyncio.to_thread(slide_figures.extract_deck, source, count)
    voice = {"piper": config.PIPER_VOICE, "kokoro": "af_heart",
             "gemini": f"{config.GEMINI_TTS_MODEL}/{config.GEMINI_TTS_VOICE}"}[tts_mode]
    batch_size = gemini_batch_size() if (prepare_script is _DEFAULT_PREPARE_SCRIPT) else 1

    script_gate = asyncio.Semaphore(render_concurrency())
    tts_gate = asyncio.Semaphore(tts_concurrency())
    video_gate = asyncio.Semaphore(video_concurrency())
    web_fig_gate = asyncio.Semaphore(1)
    used_web_titles: set[str] = set()
    use_web_figures = pipeline_video and getattr(config, "WEB_FIGURES", True)

    async def run_pipeline(tts_session, web_client):
        media_results: dict[int, tuple] = {}
        incomplete = []

        async def resolve_figures(i: int, lesson):
            # Step 1 (slide figures) and provider-generated analysis visuals always take priority.
            if (job / "analysis" / f"slide_{i}.png").is_file():
                return []
            figs = list(deck_figures.get(i) or [])
            if figs or not use_web_figures or web_client is None:
                return figs
            # Step 2 (Wikimedia Commons fallback) only runs when Step 1 found no figure for this slide.
            async with web_fig_gate:
                fig = await web_figures.find_figure(
                    job, i, lesson, client=web_client, used_titles=used_web_titles
                )
            return [fig] if fig is not None else []

        async def render_chapter(i: int, lesson):
            figs = await resolve_figures(i, lesson) if pipeline_video else []
            chapter = Chapter(job, i, lesson, f"{tts_mode}/{voice}", figures=figs) if pipeline_video else None
            track = None
            if chapter:
                async with tts_gate:
                    track = await asyncio.to_thread(chapter.restore_audio)
            if track is None:
                if use_gemini_tts:
                    track = await write_audio_gemini(job, i, lesson, tts_gate, tts_session)
                else:
                    writer = write_audio_piper if use_piper_tts else write_audio
                    async with tts_gate:
                        track = await asyncio.to_thread(writer, job, i, lesson)
                if chapter:
                    await asyncio.to_thread(chapter.save_audio, track[1])
            clip = None
            if chapter:
                async with video_gate:
                    clip = await asyncio.to_thread(chapter.encode, lesson, track[1])
            media_results[i] = (lesson, track, clip)

        async def finish_media(i: int, lesson):
            try:
                await render_chapter(i, lesson)
            except ServiceError as exc:
                # Global configuration and quota failures should still stop the job.
                if exc.status in (429, 503):
                    raise
                failure = ServiceError(f"Slide {i}: {exc}", exc.status)
                failure.slide_id = i
                incomplete.append(failure)

        async def run_batch(indices: list[int]):
            specs = [(i, *slide_args(i)) for i in indices]
            if len(specs) == 1 or batch_size <= 1:
                async with script_gate:
                    lesson = await prepare_script(job, *specs[0])
                lessons_in_batch = [lesson]
            else:
                async with script_gate:
                    lessons_in_batch = await prepare_scripts_batch(job, specs)
            await asyncio.gather(*(finish_media(i, lsn) for i, lsn in zip(indices, lessons_in_batch)))

        # A malformed slide should not cancel unrelated chapters already in flight.
        async def run_checked(indices):
            try:
                await run_batch(indices)
            except IncompleteLesson as exc:
                incomplete.append(exc)
                # A batch may already have saved one or more valid peers.
                for i in indices:
                    lesson = cached_lesson(job, i)
                    if lesson:
                        save_narration(job, i, lesson)
                        await finish_media(i, lesson)

        tasks = [asyncio.create_task(finish_media(1, first))]
        remaining = list(range(2, count + 1))
        for start in range(0, len(remaining), max(1, batch_size)):
            tasks.append(asyncio.create_task(run_checked(remaining[start:start + max(1, batch_size)])))

        try:
            await asyncio.gather(*tasks)
        except BaseException:
            for task in tasks:
                if not task.done():
                    task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            raise

        if incomplete:
            raise incomplete[0]
        ordered = [media_results[i] for i in range(1, count + 1)]
        lessons = [r[0] for r in ordered]
        tracks = [r[1] for r in ordered]
        clips = [r[2] for r in ordered] if pipeline_video else None
        if pipeline_video:
            await asyncio.to_thread(compile_video, lessons, tracks, job / "videos" / "lesson.mp4", clips)
        else:
            await asyncio.to_thread(compile_video, lessons, tracks, job / "videos" / "lesson.mp4")

    async def run_with_web(tts_session):
        if use_web_figures:
            async with httpx.AsyncClient(
                headers={"User-Agent": web_figures.USER_AGENT},
                timeout=httpx.Timeout(12.0, connect=6.0),
                follow_redirects=False,
            ) as web_client:
                await run_pipeline(tts_session, web_client)
        else:
            await run_pipeline(tts_session, None)

    if use_gemini_tts:
        async with ai_provider.gemini_tts_client().aio as tts_session:
            await run_with_web(tts_session)
    else:
        await run_with_web(None)


def run_job(source, count, locks, owner):
    from services.usage import refund_upload
    try:
        asyncio.run(render(source, count))
        verified_timeline(source.parent, count, {})
        video = source.parent / "videos" / "lesson.mp4"
        set_status(source.parent, "ready", count=count, video_hash=digest(video),
                   timeline_hash=digest(video.with_suffix(".json")))
    except Exception as exc:
        # No external response bodies, request headers or slide content in errors.
        message = str(exc) if isinstance(exc, ServiceError) else "Voice or video rendering failed."
        tb = traceback.extract_tb(exc.__traceback__)
        where = f"{Path(tb[-1].filename).name}:{tb[-1].lineno}" if tb else "unknown"
        code = getattr(exc, "status_code", None) or getattr(exc, "code", None) or getattr(exc, "status", None)
        detail = f"Render error: {type(exc).__module__}.{type(exc).__name__} (status={code}) at {where}"
        logging.getLogger("uvicorn.error").error(detail)
        print(detail)
        if owner is not None:
            refund_upload(owner)
        set_status(source.parent, "failed", message, count=count, refunded=owner is not None,
                   failed_slide=getattr(exc, "slide_id", None))
    finally:
        locks.close()
