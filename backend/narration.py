"""Prepare narration scripts from the same cached lessons used by the web app."""
from pathlib import Path

from pptx import Presentation
import pypdfium2 as pdfium

from services.vision_analyzer import analyze_slide, analyze_slides_batch


def slide_texts(source: Path):
    if source.suffix == ".pptx":
        try:
            return ["\n".join(shape.text for shape in slide.shapes if shape.has_text_frame)
                    for slide in Presentation(str(source)).slides]
        except Exception:
            # The rendered slide image is sufficient if text extraction fails.
            pass
    texts = []
    with pdfium.PdfDocument(source.with_suffix(".pdf")) as document:
        for index in range(len(document)):
            page = document[index]
            try:
                text = page.get_textpage()
                try:
                    texts.append(text.get_text_bounded()[:10000])
                finally:
                    text.close()
            except pdfium.PdfiumError:
                texts.append("")
            finally:
                page.close()
    return texts


def save_narration(job, number, lesson):
    (job / "narrations").mkdir(exist_ok=True)
    path = job / "narrations" / f"slide_{number}.txt"
    if not path.is_file() or path.read_text(encoding="utf8", errors="replace") != lesson.narration:
        path.write_text(lesson.narration, encoding="utf8")


async def prepare_script(job, number, slide_text, context=""):
    lesson = await analyze_slide(job, number, slide_text, context)
    save_narration(job, number, lesson)
    return lesson


async def prepare_scripts_batch(job, slide_specs):
    lessons = await analyze_slides_batch(job, slide_specs)
    for (number, _, _), lesson in zip(slide_specs, lessons):
        save_narration(job, number, lesson)
    return lessons
