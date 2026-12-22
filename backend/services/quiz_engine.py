"""Validate and normalize the quiz embedded in each slide's cached lesson."""
import random
import re

from pydantic import BaseModel, Field, StrictInt


class Question(BaseModel):
    question: str = Field(min_length=1)
    options: list[str] = Field(min_length=4, max_length=4)
    correct_index: StrictInt = Field(ge=0, le=3)
    explanation: str = Field(min_length=1)

    def for_browser(self):
        return {**self.model_dump(), "type": "MCQ", "correct_answer": self.options[self.correct_index]}


def clean_text(text):
    text = re.sub(r"\\?(?:<|&lt;)/?draw\b.*?(?:>|&gt;)", "", text, flags=re.I | re.S)
    text = re.sub(r"\\+(?=\r?\n)", "", text)
    text = re.sub(r"\\n(?=[\\\sA-Z]|$)", "\n", text)
    text = re.sub(r"\*\*(.+?)\*\*|__([^_]+)__", lambda m: m[1] or m[2], text)
    return re.sub(r"[ \t]+([.,?!])", r"\1", text).strip()


def clean_notes(value):
    if isinstance(value, str):
        return clean_text(value)
    if isinstance(value, list):
        return [clean_notes(v) for v in value]
    if isinstance(value, dict):
        return {k: v if k in ("code_snippet", "board", "values") else clean_notes(v)
                for k, v in value.items()}
    return value


def key(text):
    return " ".join(text.casefold().split()).rstrip(".?!")


def make_quiz(lesson, previous=()):
    from services.usage import ServiceError
    bank = {}
    for item in lesson.questions:
        fields = clean_notes(item.model_dump())
        if not all([fields["question"], fields["explanation"], *fields["options"]]):
            continue
        q = Question.model_validate(fields)
        if len({key(o) for o in q.options}) == 4:
            bank[key(q.question)] = q

    # Older cached slides contain only two MCQs. Match the saved examples to their steps.
    if len(bank) < 5:
        steps = clean_notes(lesson.notes())["steps"]
        for field, label in (("board", "worked example"), ("note", "note")):
            choices = list(dict.fromkeys(step[field] for step in steps))
            if len(choices) < 3:
                continue
            for step in steps:
                answer = step[field]
                others = [v for v in choices if v != answer]
                if len(others) == 2:
                    others.append("None of these")
                prompt = f'Which {label} goes with the step "{step["heading"]}"?'
                bank[key(prompt)] = Question(question=prompt, options=[answer, *random.sample(others, 3)],
                    correct_index=0, explanation=step["narration"])
    if len(bank) < 5:
        raise ServiceError("This slide has too few distinct questions. Try another slide.", 409)

    unseen = [k for k in bank if k not in previous]
    chosen = random.sample(unseen, min(5, len(unseen)))
    chosen += random.sample([k for k in bank if k not in chosen], 5 - len(chosen))
    random.shuffle(chosen)
    if chosen == list(previous):
        chosen.append(chosen.pop(0))
    quiz = []
    for k in chosen:
        q = bank[k].for_browser()
        random.shuffle(q["options"])
        q["correct_index"] = q["options"].index(q["correct_answer"])
        quiz.append(q)
    return quiz
