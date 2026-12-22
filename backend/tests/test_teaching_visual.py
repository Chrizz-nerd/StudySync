import base64
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from PIL import Image
import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from services import teaching_visual as tv
from services.notes_video import stages
from services.vision_analyzer import Lesson
if __package__:
    from .test_studysync import LESSON
else:
    from test_studysync import LESSON


class TestVisual(unittest.IsolatedAsyncioTestCase):
    async def test_local_reader_uses_configured_model_without_cloud_credentials(self):
        def respond(request):
            body = json.loads(request.content)
            self.assertEqual(request.url.host, "127.0.0.1")
            self.assertNotIn("authorization", request.headers)
            self.assertEqual(body["model"], "qwen2.5vl:latest")
            self.assertTrue(body["messages"][0]["images"])
            self.assertNotIn("think", body)
            review = {"status":"clear", "reading":"Point charge", "labels":["Field"], "prompt":"concept"}
            return httpx.Response(200, json={"message":{"content":json.dumps(review)}})

        with tempfile.TemporaryDirectory() as folder, patch.object(config, "OLLAMA_VISION_MODEL", "qwen2.5vl:latest"):
            path = Path(folder) / "slide.png"
            Image.new("RGB", (80, 80)).save(path)
            async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
                plan = await tv.review(path, client, local_only=True)
            self.assertEqual(plan["reading"], "Point charge")

    async def test_selection(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / "slide.png"
            Image.new("RGB", (200, 100), "red").save(source)
            buf = io.BytesIO()
            Image.new("RGB", (80, 80), "blue").save(buf, "PNG")
            result = {"artifacts": [{"base64": base64.b64encode(buf.getvalue()).decode()}]}
            for status in ["none", "clear", "blurry", "unhelpful", "missing"]:
                plan = dict(status=status, box=[0,0,.5,1], prompt="A charge", reading="Charge")
                target = source.with_name(status + ".png")
                response = {"message":{"content":json.dumps(plan)}}
                with patch.object(config, "NVIDIA_API_KEY", "test"), patch.object(tv, "request", return_value=result) as api:
                    transport = httpx.MockTransport(lambda req: httpx.Response(200, json=response))
                    async with httpx.AsyncClient(transport=transport) as local:
                        await tv.render(await tv.review(source, local), source, target)
                    self.assertEqual(api.await_count, 0 if status in ("clear","none") else 1)
                if status == "none":
                    self.assertFalse(target.exists())
                    continue
                with Image.open(target) as image:
                    self.assertEqual(image.size, (100,100) if status=="clear" else (80,80))
                    frame = list(stages(Lesson.model_validate(LESSON), 0, image))[-1][1]
                    self.assertEqual(frame.getpixel((930,428))[:3],image.getpixel((0,0)))
