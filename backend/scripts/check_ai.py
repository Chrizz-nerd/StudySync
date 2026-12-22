"""Check the real lesson endpoint with a synthetic slide, independent of user decks."""
import asyncio
from pathlib import Path
import tempfile
import sys

import httpx
from PIL import Image, ImageDraw

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config
from services import ai_provider
from services.usage import ServiceError, check_usage
from services.vision_analyzer import analyze_slide


async def sample_lesson():
    with tempfile.TemporaryDirectory() as folder:
        job = Path(folder)
        (job / "slides").mkdir()
        with Image.new("RGB", (800, 450), "white") as slide:
            draw = ImageDraw.Draw(slide)
            draw.text((50, 50), "Counting circles", fill="black", font_size=44)
            for x in (100, 300, 500):
                draw.ellipse((x, 160, x + 120, 280), fill="navy")
            draw.text((50, 340), "One circle plus two circles equals three.", fill="black", font_size=30)
            slide.save(job / "slides" / "slide_1.png")
        return await analyze_slide(job, 1)


def main():
    try:
        ai_provider.ensure_configured()
        check_usage(ai=1)
        if config.AI_PROVIDER == "openrouter":
            print("Checking OpenRouter connectivity...")
            # No key or slide is sent until the public endpoint responds.
            with httpx.stream("GET", "https://openrouter.ai/api/v1/models", timeout=12) as response:
                ai_provider.check_response(response.status_code)
        else:
            print(f"Checking {config.AI_PROVIDER} connectivity...")
        print("Requesting a sample lesson. This can take a minute...")
        lesson = asyncio.run(sample_lesson())
    except httpx.TimeoutException:
        print(ai_provider.TIMEOUT_ERROR)
    except httpx.HTTPError:
        print(ai_provider.CONNECTION_ERROR)
    except ServiceError as exc:
        print(str(exc))
    except OSError:
        print("Check that StudySync can access its local data and temporary folders.")
    else:
        print(f"Success! Received narration, notes, {len(lesson.questions)} quiz questions "
              f"and {len(lesson.suggestions)} suggestions.")
        if "circle" in lesson.image_reading.casefold():
            print("Cloud image reading identified the circles in the sample image.")
        else:
            print("Cloud image reading could not be verified on the sample image.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
