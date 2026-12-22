"""Draw study notes from the lesson plan. A rendered source page is never a video frame."""
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

import imageio_ffmpeg
from PIL import Image, ImageDraw, ImageFont

import config
from services.usage import ServiceError

PAPER = "#F9F8F1"
INK = "#122E39"
TEAL = "#08736C"
MUTED = "#4C646A"
GOLD = "#FFDA76"
WHITE = "#FFFFFF"


@lru_cache(maxsize=96)
def font(size, style="normal"):
    for name in {
        "bold": ("segoeuib.ttf", "DejaVuSans-Bold.ttf", "Arial Bold.ttf"),
        "normal": ("segoeui.ttf", "DejaVuSans.ttf", "Arial.ttf"),
        "mono": ("consola.ttf", "DejaVuSansMono.ttf", "Courier New.ttf"),
    }[style]:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def fit(text, width, height, size, style="normal"):
    """Fit by measured pixel width, including indented code and long tokens."""
    for px in range(size, 11, -2):
        face = font(px, style)
        lines = []
        for paragraph in text.strip("\n").splitlines():
            line = ""
            for i, word in enumerate(paragraph.expandtabs(4).split(" ")):
                candidate = (line + " " if i else "") + word
                if face.getlength(candidate) <= width:
                    line = candidate
                    continue
                if line:
                    lines.append(line)
                line = ""
                for char in word:
                    if face.getlength(line + char) > width:
                        lines.append(line)
                        line = ""
                    line += char
            lines.append(line)
        spacing = int(px * 1.3)
        if len(lines) * spacing <= height:
            return face, lines, spacing
    raise ServiceError("A note is too long for the video. Please try a shorter example.")


def block(draw, text, bounds, size, color, style="normal", center=False):
    x, y, w, h = bounds
    face, lines, spacing = fit(text, w, h, size, style)
    y += (h - spacing * len(lines)) // 2
    for line in lines:
        draw.text((x + w // 2 if center else x, y + spacing // 2), line, font=face,
                  fill=color, anchor="mm" if center else "lm")
        y += spacing


@lru_cache(maxsize=1)
def paper():
    page = Image.new("RGB", (1280, 720), PAPER)
    pen = ImageDraw.Draw(page)
    for x in range(12, 1280, 24):
        for y in range(12, 720, 24):
            pen.ellipse((x, y, x + 1, y + 1), fill="#DADFD8")
    pen.rectangle((0, 0, 12, 719), fill=TEAL)
    pen.rounded_rectangle((66, 38, 100, 72), 9, fill=TEAL)
    for i, length in enumerate((18, 18, 11)):
        pen.line((74, 48 + i*7, 74 + length, 48 + i*7), fill=WHITE, width=3)
    pen.text((113, 54), "StudySync", fill=INK, font=font(26, "bold"), anchor="lm")
    pen.line((275, 40, 275, 71), fill="#ACBFBA", width=2)
    pen.line((66, 95, 1214, 95), fill="#CAD6CE", width=2)
    return page


def _normalize_visuals(visual_input):
    """Normalize a single Path, a Figure, or a sequence of Figures/Paths into (Path, credit) pairs."""
    if not visual_input:
        return []
    items = visual_input if isinstance(visual_input, (list, tuple)) else [visual_input]
    result = []
    for item in items:
        if item is None:
            continue
        path = Path(getattr(item, "path", item))
        if path.is_file():
            credit = str(getattr(item, "credit", "") or "").strip()
            result.append((path, credit))
    return result


def _step_visual(visuals, step_index):
    """Map slide figures in reading order across steps (1 figure -> step 0; N figures -> steps 0..N-1)."""
    if step_index < len(visuals):
        return visuals[step_index]
    return None


def _draw_visual_card(frame, draw, visual, credit=""):
    card = (646, 230, 1214, 632)
    draw.rounded_rectangle(card, 18, fill=WHITE, outline="#C8D6CE", width=2)
    credit = (credit or "").strip()
    footer = 28 if credit else 0
    box_x, box_y = card[0] + 12, card[1] + 12
    box_w = (card[2] - card[0]) - 24
    box_h = (card[3] - card[1]) - 24 - footer
    image = visual.copy()
    image.thumbnail((box_w, box_h), Image.Resampling.LANCZOS)
    frame.paste(image, (box_x + (box_w - image.width) // 2, box_y + (box_h - image.height) // 2))
    if credit:
        face = font(14, "normal")
        label = credit
        while len(label) > 12 and face.getlength(label) > box_w:
            label = label[:-2].rstrip() + "…"
        draw.text((card[2] - 14, card[3] - 14), label, font=face, fill=MUTED, anchor="rm")


def stages(lesson, index, visual=None, credit=""):
    step = lesson.steps[index]
    frame = paper().copy()
    d = ImageDraw.Draw(frame)
    block(d, lesson.title, (300, 27, 660, 56), 25, MUTED, "bold")
    d.text((1212, 54), f"STEP  {index+1:02}  /  {len(lesson.steps):02}",
           font=font(23, "bold"), fill=TEAL, anchor="rm")
    block(d, step.heading, (66, 109, 1148, 99), 60, INK, "bold")
    d.rounded_rectangle((68, 212, 209, 220), 4, fill=GOLD)
    count = len(lesson.steps)
    pitch = 1148 / count
    for i in range(count):
        x = 66 + i*pitch
        d.rounded_rectangle((x, 666, x + pitch - 9, 674), 4,
                            fill=TEAL if i <= index else "#CFDAD5")
    yield 0, frame.copy()
    if visual is not None:
        _draw_visual_card(frame, d, visual, credit)
        yield .055, frame.copy()
        block(d, step.note, (68, 235, 550, 155), 31, INK)
        yield .14, frame.copy()
        d.rounded_rectangle((66, 407, 622, 632), 20, fill=INK)
        board = step.board
        values = [str(v) for v in step.values]
        if values:
            board = "   ".join(values) + "\n" + board
        block(d, board, (86, 420, 516, 195), 30, WHITE, "mono")
        yield .32, frame.copy()
        return
    block(d, step.note, (68, 230, 1142, 117), 35, INK)
    yield .065, frame.copy()

    values = [str(v) for v in step.values]
    chips = bool(values) and len(values) <= 10 and max(map(len, values)) <= 12
    if chips:
        pitch = min(165, 1136 / len(values))
        start = (1280 - len(values)*pitch) / 2
        def cell(i, active):
            x = int(start + i*pitch + 6)
            w = int(pitch - 12)
            d.rounded_rectangle((x, 369, x+w, 457), 14, fill=GOLD if active else WHITE,
                                outline="#BC8923" if active else "#B7CBC6", width=2)
            block(d, values[i], (x+5, 370, w-10, 84), 46, INK, "bold", True)
            d.text((x+w/2, 477), str(i), fill=MUTED, font=font(20, "mono"), anchor="mm")
        for i in range(len(values)):
            cell(i, False)
        yield .16, frame.copy()
        for position, i in enumerate(step.focus[:10]):
            if 0 <= i < len(values):
                cell(i, True)
                yield .17 + .09 * position / min(10, len(step.focus)), frame.copy()
        yield .27, frame.copy()
    top = 505 if chips else 367
    board = step.board
    if values and not chips:
        board = "   ".join(values) + "\n" + board
    d.rounded_rectangle((66, top, 1214, 633), 21, fill=INK)
    d.rounded_rectangle((93, top+28, 100, 605), 3, fill="#5BD7BF")
    face, lines, spacing = fit(board, 1056, 625-top-8, 36 if chips else 43, "mono")
    y = (top + 633 - spacing*len(lines)) // 2
    for i, line in enumerate(lines):
        d.text((126, y + spacing//2), line, font=face, fill=WHITE, anchor="lm")
        y += spacing
        yield (.37 if chips else .20) + .40 * i / len(lines), frame.copy()


def encode_chapter_video(lesson, durations, visual_path, target):
    """Render one chapter's video-only H.264 clip for fast parallel encoding."""
    if not lesson.steps or len(durations) != len(lesson.steps):
        raise ServiceError("The lesson and the voice track do not match.")
    target = Path(target)
    partial = target.with_suffix(".partial.mp4")
    with TemporaryDirectory(dir=target.parent) as folder:
        root = Path(folder)
        frames = []
        clock = 0.0
        visuals = _normalize_visuals(visual_path)
        for index, duration in enumerate(durations):
            visual = None
            credit = ""
            chosen = _step_visual(visuals, index)
            if chosen is not None:
                vpath, credit = chosen
                with Image.open(vpath) as source:
                    visual = source.convert("RGB")
            for fraction, page in stages(lesson, index, visual, credit):
                name = f"note{len(frames):04}.png"
                page.save(root / name, compress_level=1)
                frames.append((name, round((clock + duration * fraction) * 25)))
            clock += duration
        lines = ["ffconcat version 1.0"]
        for (name, start), (_, end) in zip(frames, frames[1:] + [("", round(clock * 25) + 3)]):
            if end > start:
                lines += [f"file {name}", f"duration {(end - start) / 25:.3f}"]
        lines.append(f"file {frames[-1][0]}")
        manifest = root / "frames.txt"
        manifest.write_text("\n".join(lines) + "\n", encoding="ascii")
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
            "-f", "concat", "-safe", "1", "-i", str(manifest),
            "-t", f"{clock:.5f}", "-vf", "fps=10,format=yuv420p",
            "-c:v", "libx264", "-threads", "2", "-preset", "ultrafast",
            "-crf", "18", "-video_track_timescale", "10000", "-an",
            str(partial),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except subprocess.CalledProcessError:
            partial.unlink(missing_ok=True)
            raise ServiceError("Could not encode the study notes video.") from None
        partial.replace(target)
    return target


def mux_lesson(lessons, tracks, chapter_videos, target):
    """Join pre-encoded H.264 chapters with -c:v copy against one continuous PCM audio clock."""
    import soundfile as sf
    if not lessons or len(lessons) != len(tracks) or len(chapter_videos) != len(lessons):
        raise ServiceError("Missing chapter audio.")
    target = Path(target)
    with TemporaryDirectory(dir=target.parent) as folder:
        root = Path(folder)
        partial = root / "lesson.mp4"
        audio = root / "lesson.wav"
        timeline = []
        chapter_lines = ["ffconcat version 1.0"]
        with sf.SoundFile(audio, "w", samplerate=24000, channels=1) as stream:
            for slide, (lesson, (path, durations), clip) in enumerate(zip(lessons, tracks, chapter_videos), 1):
                if not lesson.steps or len(durations) != len(lesson.steps):
                    raise ServiceError("The lesson and the voice track do not match.")
                clock = stream.tell() / stream.samplerate
                chapter_start = clock
                with sf.SoundFile(path) as source:
                    if source.samplerate != stream.samplerate or source.channels != 1:
                        raise ServiceError("Unexpected narration format.")
                    for chunk in source.blocks(blocksize=65536, dtype="int16"):
                        stream.write(chunk)
                for index, duration in enumerate(durations):
                    step = lesson.steps[index]
                    timeline.append(dict(slide=slide, step=index, start=round(clock, 5),
                                         heading=step.heading, text=step.narration))
                    clock += duration
                if abs(clock - stream.tell() / stream.samplerate) > .001:
                    raise ServiceError("Narration timing mismatch.")
                clip_path = Path(clip).resolve().as_posix().replace("'", "'\\''")
                chapter_lines.append(f"file '{clip_path}'")
                chapter_lines.append(f"duration {clock - chapter_start:.5f}")
        manifest = root / "chapters.txt"
        manifest.write_text("\n".join(chapter_lines) + "\n", encoding="utf-8")
        cmd = [
            imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", str(manifest),
            "-i", str(audio),
            "-t", f"{clock:.5f}",
            "-c:v", "copy",
            "-c:a", "aac", "-b:a", "128k",
            "-movflags", "+faststart",
            str(partial),
        ]
        try:
            subprocess.run(cmd, check=True, capture_output=True)
        except subprocess.CalledProcessError:
            partial.unlink(missing_ok=True)
            raise ServiceError("Could not encode the study notes video.") from None
        target.with_suffix(".json").write_text(json.dumps(timeline), encoding="utf-8")
        partial.replace(target)


def encode_lesson(lessons, tracks, target, chapter_videos=None):
    """Encode chapters in parallel (if not already pre-encoded) and mux against one PCM clock."""
    if not lessons or len(lessons) != len(tracks):
        raise ServiceError("Missing chapter audio.")
    target = Path(target)
    if chapter_videos is not None and len(chapter_videos) == len(lessons) and all(Path(p).is_file() for p in chapter_videos):
        mux_lesson(lessons, tracks, chapter_videos, target)
        return
    with TemporaryDirectory(dir=target.parent) as folder:
        root = Path(folder)
        jobs = []
        for slide, (lesson, (_, durations)) in enumerate(zip(lessons, tracks), 1):
            visual = target.parent.parent / "analysis" / f"slide_{slide}.png"
            clip = root / f"chapter_{slide:03}.mp4"
            jobs.append((lesson, durations, visual, clip))
        workers = min(len(jobs), max(1, int(getattr(config, "VIDEO_CONCURRENCY", 2))))
        if workers <= 1:
            clips = [encode_chapter_video(*job_args) for job_args in jobs]
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                clips = list(pool.map(lambda args: encode_chapter_video(*args), jobs))
        mux_lesson(lessons, tracks, clips, target)
