"""One multimodal request per slide, shared by narration, notes, suggestions and quiz."""
import json
from pathlib import Path

from pydantic import BaseModel, Field, ValidationError, field_validator, model_validator

from services import cloud_reader, teaching_visual
import config
from services.quiz_engine import Question
from services.usage import IncompleteLesson, ServiceError


class TeachingStep(BaseModel):
    heading: str = Field(min_length=1)
    note: str = Field(min_length=1)
    board: str = Field(min_length=1)
    narration: str = Field(min_length=1)
    values: list[str | int | float] = Field(default_factory=list)
    focus: list[int] = Field(default_factory=list)


class Lesson(BaseModel):
    image_reading: str = ""
    title: str
    definition: str = Field(min_length=1)
    key_points: list[str] = Field(min_length=1)
    narration: str = ""
    steps: list[TeachingStep] = Field(default_factory=list)
    suggestions: list[str] = Field(min_length=3, max_length=3)
    questions: list[Question] = Field(min_length=2, max_length=8)
    chart_description: str = ""
    chart_coords: dict | None = None
    table_data: str = ""
    diagram_description: str = ""
    diagram_coords: dict | None = None
    equation_text: str = ""
    code_snippet: str = ""
    visual_query: str = ""

    @field_validator("image_reading", mode="before")
    @classmethod
    def normalize_reading(cls, value):
        # Optional evidence should never invalidate an otherwise complete lesson.
        if isinstance(value, list):
            value = "\n".join(line for line in value if isinstance(line, str))
        return value.strip() if isinstance(value, str) else ""

    @model_validator(mode="after")
    def assemble_script(self):
        if self.steps:
            self.narration = "\n\n".join(step.narration for step in self.steps)
        elif not self.narration:
            raise ValueError("Missing teaching script")
        return self

    def notes(self):
        details = self.model_dump(exclude={"questions", "suggestions", "narration"})
        for key, field in (("chart", "chart_description"), ("table", "table_data"),
                           ("diagram", "diagram_description"), ("equation", "equation_text"),
                           ("code", "code_snippet")):
            details["has_" + key] = bool(details[field])
        return details


PROMPT = """Write an original, beginner-friendly video lesson using the supplied source as evidence.
Teach the subject directly. Never describe the page, its layout or what 'the slide shows'.
Ignore headers, dates, branding and page numbers. Use nearby context only to resolve continuations.
Keep all important facts, conditions, numbers and terminology accurate. Explain WHY each step works.
Return a JSON object containing these required fields:
title (short topic name), definition (plain English), key_points (3 concise revision notes),
steps (array of 4 to 7 teaching steps, each with these fields):
  heading: a short meaningful heading, up to 42 characters,
  note: one or two sentences for the student's notebook, up to 135 characters,
  board: the actual worked calculation, short code, causal chain, comparison or concrete example
         to write on screen. Use up to three short lines of 45 characters each. No Markdown.
  narration: 35 to 60 words of natural spoken English teaching this step. Explain the board in
         conversational language, anticipate confusion, and connect to the next idea. Speak
         symbols as words. No stage directions, no bullet labels, no filler.
  Optional values: array of up to 9 short numbers or labels for a sequence or an array trace.
  Optional focus: zero-based integer indices into values to highlight at this step.
Choose the explanation that fits this page. Vary the opening and progression across pages.
For an overview introduce the central problem and map the ideas, without inventing a calculation.
For a formula work through a concrete example with units and check the answer.
For a diagram follow the labels, directions and relationships. For a comparison explain the
key difference and its consequence. For code trace inputs and changing values.
For theory use a concrete application or address a likely misconception.
Use original examples only when needed and label them as examples. Do not invent source facts.
Other required top-level fields:
suggestions (array of exactly 3 questions a student could ask),
questions (array of exactly 6 distinct multiple-choice questions).
Mix recall, reasoning, application and common misconceptions. Stay grounded in the lesson.
Keep options and explanations short. Never refer to option letters, positions, all or none of the above.
Use plain text throughout, without Markdown, drawing commands, or LaTeX. Keep code literal.
Each question object must contain question (string), options (array of exactly 4 distinct strings),
correct_index (integer from 0 through 3), and explanation (string justifying the correct answer).
Use these optional string fields when relevant: chart_description, diagram_description,
table_data (plain text), equation_text, code_snippet, visual_query (2 to 4 plain English
topic words for an educational diagram ONLY when this page lacks a useful diagram of its own;
leave empty for overview/agenda/template/conclusion pages). If a chart or diagram is present include
chart_coords or diagram_coords as an object with x, y, width, height expressed as fractions
of image size. Escape quotes, backslashes and newlines properly. No text outside JSON."""


def lesson_path(job: Path, slide_id: int):
    return job / "analysis" / f"slide_{slide_id}.json"


def cached_lesson(job, slide_id):
    try:
        lesson = Lesson.model_validate_json(lesson_path(job, slide_id).read_bytes())
    except (FileNotFoundError, ValidationError):
        return None
    return lesson if len(lesson.steps) >= 3 else None


async def analyze_slide(job: Path, slide_id: int, slide_text="", context=""):
    target = lesson_path(job, slide_id)
    cached = cached_lesson(job, slide_id)
    if cached:
        return cached
    image = job / "slides" / f"slide_{slide_id}.png"
    # Transport retries are handled separately. Only retry missing or malformed content.
    attempts = 2 if config.AI_PROVIDER == "gemini" else 1
    for attempt in range(attempts):
        prompt = PROMPT
        if attempt:
            prompt += "\nThe previous response was incomplete. Use four concise steps and include every required field and all six quiz questions."
        try:
            raw = await cloud_reader.read_and_teach(image, slide_text, context, prompt)
            lesson = Lesson.model_validate(raw)
            if len(lesson.steps) >= 3:
                break
        except (ValidationError, IncompleteLesson):
            pass
    else:
        raise IncompleteLesson(f"Slide {slide_id} returned an incomplete lesson. Resume to retry it.")
    target.parent.mkdir(exist_ok=True)
    if config.AI_PROVIDER == "nvidia":
        plan = raw["_visual_plan"]
        if plan["status"] == "clear":
            await teaching_visual.render(plan, image, target.with_suffix(".png"))
        elif plan["status"] != "none":
            teaching_visual.local_diagram(plan, lesson, target.with_suffix(".png"))
        target.with_suffix(".visual.txt").write_text(json.dumps(plan), encoding="utf8")
    elif config.AI_PROVIDER == "ollama" and config.NVIDIA_VISUALS:
        await teaching_visual.render(raw["_visual_plan"], image, target.with_suffix(".png"))
    tmp = target.with_suffix(".tmp")
    tmp.write_text(lesson.model_dump_json(), encoding="utf-8")
    tmp.replace(target)
    return lesson


async def analyze_slides_batch(job: Path, slide_specs: list[tuple[int, str, str]]):
    """Analyze 2-3 slides in one Gemini request, falling back to 1-by-1 for any invalid slide."""
    if len(slide_specs) == 1 or config.AI_PROVIDER != "gemini":
        return [await analyze_slide(job, sid, text, ctx) for sid, text, ctx in slide_specs]

    lessons: dict[int, Lesson] = {}
    pending = []
    for sid, text, ctx in slide_specs:
        cached = cached_lesson(job, sid)
        if cached:
            lessons[sid] = cached
        else:
            pending.append((sid, job / "slides" / f"slide_{sid}.png", text, ctx))

    if len(pending) == 1:
        sid, _, text, ctx = pending[0]
        lessons[sid] = await analyze_slide(job, sid, text, ctx)
    elif pending:
        try:
            raw_list = await cloud_reader.read_and_teach_batch(pending, PROMPT)
        except ServiceError as exc:
            # Propagate auth/quota/network errors; fall back to solo slides on malformed JSON, timeout, or 502.
            if exc.status not in (502, 504):
                raise
            raw_list = []

        if len(raw_list) == len(pending):
            for (sid, _, _, _), raw in zip(pending, raw_list):
                try:
                    lesson = Lesson.model_validate(raw)
                    if len(lesson.steps) < 3:
                        continue
                except ValidationError:
                    continue
                target = lesson_path(job, sid)
                target.parent.mkdir(exist_ok=True)
                tmp = target.with_suffix(".tmp")
                tmp.write_text(lesson.model_dump_json(), encoding="utf-8")
                tmp.replace(target)
                lessons[sid] = lesson

        # Automatic 1-slide fallback for any slide that failed batch validation.
        failure = None
        for sid, _, text, ctx in pending:
            if sid not in lessons:
                try:
                    lessons[sid] = await analyze_slide(job, sid, text, ctx)
                except IncompleteLesson as exc:
                    failure = failure or exc
        if failure:
            raise failure

    return [lessons[sid] for sid, _, _ in slide_specs]


def read_lesson(job, slide_id):
    target = lesson_path(job, slide_id)
    if not target.is_file():
        if (job / "slides" / f"slide_{slide_id}.png").is_file():
            raise ServiceError("This slide is still being prepared.", 409)
        raise ServiceError("Slide not found.", 404)
    lesson = cached_lesson(job, slide_id)
    if lesson is None:
        raise ServiceError("This slide's saved lesson is damaged. Resume the presentation to repair it.", 409)
    return lesson
