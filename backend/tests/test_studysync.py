"""Offline API checks. The optional media tests use Kokoro and FFmpeg locally."""
import base64
import io
import json
import os
import re
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

import httpx
from fastapi.testclient import TestClient
from filelock import FileLock
from PIL import Image, ImageDraw
from pptx import Presentation

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import config
from scripts import check_ai
import lesson_processor
from services import ai_provider
from services.usage import ServiceError, check_usage
from server import app

QUIZ = {"question": "How many?", "correct_index": 0, "explanation": "One.",
        "options": ["1", "2", "3", "4"]}
LESSON = {"title": "Numbers", "key_points": ["One"], "definition": "Counting.",
          "steps": [
              {"heading":"Start", "note":"Count one object.", "board":"1", "narration":"Start with one."},
              {"heading":"Add one", "note":"Add a second object.", "board":"1 + 1 = 2",
               "values":[1,2], "focus":[1], "narration":"Add one more."},
              {"heading":"Check", "note":"We have two.", "board":"2", "narration":"Now count to two."}],
          "suggestions": ["One?", "Two?", "Three?"], "questions": [QUIZ, QUIZ]}


def check_video(case, video, min_seconds, min_volume, times=()):
    import subprocess
    import imageio_ffmpeg
    import numpy as np

    reader = imageio_ffmpeg.read_frames(str(video))
    try:
        metadata = next(reader)
    finally:
        reader.close()
    case.assertEqual(tuple(metadata['size']), (1280, 720))
    case.assertGreater(metadata['duration'], min_seconds)
    ffmpeg = [imageio_ffmpeg.get_ffmpeg_exe(), '-v', 'error', '-nostdin', '-i', str(video)]
    audio = subprocess.check_output(ffmpeg + ['-map', '0:a:0', '-f', 'f32le', '-'], timeout=60)
    samples = np.frombuffer(audio, dtype='<f4')
    case.assertGreater(samples.size, 0)
    case.assertGreater(np.abs(samples).max(), min_volume)
    frames = []
    for timestamp in times:
        frame = subprocess.check_output(ffmpeg + [
            '-ss', str(timestamp), '-frames:v', '1', '-pix_fmt', 'rgb24', '-f', 'rawvideo', '-'
        ], timeout=60)
        case.assertEqual(len(frame), 1280 * 720 * 3)
        frames.append(np.frombuffer(frame, dtype=np.uint8).astype(float))
    return frames


def pdf(count=1):
    buffer = io.BytesIO()
    image = Image.new("RGB", (240, 150), "white")
    image.save(buffer, format="PDF", save_all=True, append_images=[image] * (count-1))
    return buffer.getvalue()


def pptx():
    buf = io.BytesIO()
    deck = Presentation()
    slide = deck.slides.add_slide(deck.slide_layouts[0])
    slide.shapes.title.text = "Counting"
    slide.placeholders[1].text = "One, two, three, four."
    deck.save(buf)
    return buf.getvalue()


class TestProvider(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.enterContext(patch.object(config, "AI_PROVIDER", "openrouter"))

    def test_rate_limit_details(self):
        cases = [
            ({"metadata": {"limit_source": "upstream_provider_shared_pool"}}, "provider is busy"),
            ({"metadata": {"raw": "private model is temporarily rate-limited upstream"}}, "provider is busy"),
            ({"message": "Rate limit exceeded: free-models-per-day"}, "daily free AI limit"),
            ({"metadata": {"limit_source": "openrouter_free_tier_per_minute"}}, "per-minute"),
            ({"message": "private"}, "first attempt"),
        ]
        for info, text in cases:
            response = httpx.Response(429, json={"error": info}, headers={"Retry-After": "60"})
            with patch.object(ai_provider.time, "time", return_value=1800000000), self.assertRaises(ServiceError) as error:
                ai_provider.check_http_response(response)
            self.assertIn(text, str(error.exception))
            self.assertIn("13:31:00 IST", str(error.exception))
            self.assertNotIn("private", str(error.exception))
        with patch.object(ai_provider.time, "time", return_value=1800000000):
            self.assertIn("13:31:00 IST", ai_provider.retry_hint({"x-ratelimit-reset": "1800000060000"}))
            self.assertEqual(ai_provider.retry_hint({"retry-after": "invalid"}), "Try again later.")

    async def test_transport_config(self):
        with patch.object(config, "OPENROUTER_API_KEY", "test-only"):
            async with ai_provider.client() as client:
                self.assertFalse(client.follow_redirects)
                self.assertEqual(client.headers["Authorization"], "Bearer test-only")

    async def test_error_redaction(self):
        with patch.multiple(config, OPENROUTER_API_KEY="test-only",
                            OPENROUTER_MODEL="google/gemma-4-31b-it:free"):
            for code, expected in ((401, 503), (429, 429), (500, 502)):
                def respond(request):
                    return httpx.Response(code, text="private response")
                with patch.object(ai_provider, "client", return_value=httpx.AsyncClient(
                        transport=httpx.MockTransport(respond))):
                    with self.assertRaises(ServiceError) as error:
                        async for _ in ai_provider.chat_stream([]):
                            self.fail("Unexpected success")
                    self.assertEqual(error.exception.status, expected)
                    self.assertNotIn("private response", str(error.exception))


class TestStudySync(unittest.TestCase):
    def setUp(self):
        scratch = config.BASE_DIR.parent / ".tools"
        scratch.mkdir(exist_ok=True)
        temp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        ai_provider.reset_gemini_rpm()
        self.enterContext(patch.multiple(config, DATA_DIR=self.root, JOBS_DIR=self.root / "jobs",
                                        PERSONAL_MODE=False, AI_PROVIDER="openrouter",
                                        TTS_PROVIDER="kokoro", GEMINI_RPM=0, GEMINI_BATCH_SIZE=2,
                                        WEB_FIGURES=False,
                                        OPENROUTER_API_KEY="test-only",
                                        OPENROUTER_MODEL="google/gemma-4-31b-it:free"))
        self.enterContext(patch.object(config, "setting", return_value=""))
        if self._testMethodName not in {"test_pdf_media", "test_pptx_media", "test_female_video",
                                        "test_ordered_video", "test_gemini_tts_and_parallel_video_pipeline",
                                        "test_piper_tts_and_parallel_video_pipeline", "test_reuse_unaffected_chapters",
                                        "test_web_figures_wikimedia_fallback_and_precedence"}:
            self.enterContext(patch.object(lesson_processor, "write_audio"))
            self.enterContext(patch.object(lesson_processor, "compile_video", side_effect=self.fake_video))
        self.calls = []

        def responder(request):
            self.calls.append(request)
            body = json.loads(request.content)
            self.assertEqual(body["model"], "google/gemma-4-31b-it:free")
            self.assertEqual(body["provider"]["max_price"]["completion"], 0)
            self.assertRegex(body["messages"][-1]["content"][1]["image_url"]["url"],
                             r"^data:image/(png|jpeg);base64,")
            if body["stream"]:
                return httpx.Response(200, text=': heartbeat\n\ndata: {"choices":[{"delta":{"content":"RELATED|Hi"}}]}\n\ndata: [DONE]\n\n')
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(LESSON)}}]})

        self.enterContext(patch.object(ai_provider, "client", side_effect=lambda:
                          httpx.AsyncClient(transport=httpx.MockTransport(responder))))
        self.client = self.enterContext(TestClient(app))

    def upload(self, content=None, name="test.pdf"):
        return self.client.post("/upload", files={"file": (name, pdf() if content is None else content)})

    def test_landing_and_workspace(self):
        home = self.client.get("/")
        self.assertEqual(home.status_code, 200)
        self.assertEqual(self.client.get("/static/index.html").content, home.content)
        self.assertIn("<title>StudySync", home.text)
        self.assertIn("/studysync/robot_projection.jpg", home.text)
        self.assertIn("/studysync/hologram_beam.png", home.text)
        self.assertEqual(self.client.get("/static/avatar_male.mp4").status_code, 404)
        about = home.text.split('id="about"', 1)[1].split("</section>", 1)[0]
        self.assertIn("grid-cols-2", about)
        self.assertEqual(about.count("row-start-1"), 2)
        self.assertEqual(about.count("row-start-4"), 2)
        self.assertIn("row-start-2 col-span-2", about)
        self.assertIn("row-start-3 col-span-2", about)
        self.assertGreaterEqual(home.text.count('href="/static/workspace.html"'), 2)
        assets = set(re.findall(r'(?:href|src)="(/studysync/[^"]+)"', home.text))
        self.assertTrue(any(path.endswith(".js") for path in assets))
        self.assertTrue(any(path.endswith(".css") for path in assets))
        for path in assets:
            response = self.client.get(path)
            self.assertEqual(response.status_code, 200, path)
            self.assertTrue(response.content, path)
        workspace = self.client.get("/static/workspace.html")
        self.assertIn("<title>StudySync", workspace.text)
        self.assertIn('id="file-uploader"', workspace.text)
        self.assertIn('id="upload-error"', workspace.text)
        self.assertIn('aria-label="Close error"', workspace.text)
        self.assertIn('id="playback-error"', workspace.text)
        self.assertNotIn('alert(', self.client.get("/static/app.js").text)
        self.assertIn('href="/"', workspace.text)
        self.assertNotIn("avatar", workspace.text.lower())
        self.assertNotIn('id="narrator-voice-select"', workspace.text)
        self.assertIn('<video id="activeSlideVideo"', workspace.text)
        self.assertIn('id="lesson-seek"', workspace.text)
        self.assertIn('id="lesson-speed"', workspace.text)
        for removed in ('robot_projection.jpg', 'Dashboard', 'My Library', 'Notifications', 'Archive'):
            self.assertNotIn(removed, workspace.text)
        self.assertIn('id="progress-link" href="/static/workspace.html?skipUpload=true&amp;view=progress"', workspace.text)
        self.assertIn('id="open-lesson"', workspace.text)
        self.assertIn('popovertarget="workspace-settings"', workspace.text)
        settings = workspace.text.split('id="workspace-settings"', 1)[1].split('</section>', 1)[0]
        for control in ('value="dark"', 'value="light"', 'id="lesson-volume"', 'id="mute-lesson"', 'Support'):
            self.assertIn(control, settings)
        sidebar = workspace.text.split('id="workspace-nav"', 1)[1].split('</aside>', 1)[0]
        for removed in ('Support', 'Learning Mode', 'StudySync Tutor'):
            self.assertNotIn(removed, sidebar)
        self.assertIn('aria-controls="solver-sidebar-card" aria-expanded="true"', sidebar)
        self.assertIn('<aside id="solver-sidebar-card" aria-labelledby="solver-title"', workspace.text)
        self.assertNotIn('<aside id="solver-sidebar-card" hidden', workspace.text)
        self.assertIn('aria-label="Close Doubt Solver"', workspace.text)
        self.assertNotIn('cdn.tailwindcss.com', workspace.text)
        for asset in ('styles.css', 'workspace-utilities.css', 'workspace-icons.svg'):
            self.assertIn('/static/' + asset, workspace.text)
            self.assertEqual(self.client.get('/static/' + asset).status_code, 200)
        self.assertEqual(re.findall(r'id="nav-([\w-]+)"', workspace.text),
                         ["workspace", "solver", "notes", "resources", "quiz"])
        self.assertEqual(re.findall(r'<select id="([^"]+)"', workspace.text), ["lesson-speed"])
        self.assertNotIn('/speech/', self.client.get("/static/app.js").text)
        self.assertNotIn("avatar", self.client.get("/static/app.js").text.lower())
        self.assertFalse(self.calls)

    def test_workspace_refresh_signals(self):
        path = "/static/workspace.html?skipUpload=true"
        for control in ("", "max-age=0"):
            response = self.client.get(path, headers={"Cache-Control": control})
            self.assertEqual(response.status_code, 200)
            self.assertNotIn("Server-Timing", response.headers)
        bypass = self.client.get(path, headers={"Cache-Control": "no-cache", "Pragma": "no-cache"})
        self.assertEqual(bypass.headers["Server-Timing"], "cache-bypass")
        self.assertEqual(bypass.headers["Cache-Control"], "no-store")
        self.assertIn("navigationEntry?.type === 'reload'", bypass.text)
        self.assertNotIn("Server-Timing", self.client.get("/", headers={"Cache-Control": "no-cache"}).headers)
        self.assertFalse(self.calls)

    def test_connection_check(self):
        with patch.object(httpx, "stream") as probe:
            probe.return_value.__enter__.return_value.status_code = 200
            self.assertEqual(check_ai.main(), 0)
        self.assertEqual(len(self.calls), 1)
        self.assertFalse(config.JOBS_DIR.exists())
        check_usage(ai=config.DAILY_AI_CALLS - 1)
        with self.assertRaises(ServiceError):
            check_usage(ai=config.DAILY_AI_CALLS)

    def test_offline_check_does_not_spend_quota(self):
        with patch.object(httpx, "stream", side_effect=httpx.ConnectError("offline")):
            self.assertEqual(check_ai.main(), 1)
        self.assertFalse(self.calls)
        check_usage(ai=config.DAILY_AI_CALLS)

    def test_render_connection_errors(self):
        for error, message in ((httpx.ConnectError, ai_provider.CONNECTION_ERROR),
                               (httpx.ReadTimeout, ai_provider.TIMEOUT_ERROR)):
            def offline(request):
                raise error("private transport details")
            with patch.object(ai_provider, "client", side_effect=lambda:
                              httpx.AsyncClient(transport=httpx.MockTransport(offline))):
                self.assertEqual(self.upload().status_code, 200)
                info = self.client.get("/slides").json()
                self.assertEqual(info["status"], "failed")
                self.assertEqual(info["error"], message)

    @staticmethod
    def fake_video(lessons, tracks, target):
        target.write_bytes(b"\x00\x00\x00\x0cftypisom")
        target.with_suffix(".json").write_text(json.dumps([{"slide":i, "step":0, "start":i-1,
                                                           "text":"Test", "heading":"Test"}
                                                         for i in range(1, len(lessons)+1)]))

    def test_female_video(self):
        import numpy as np
        with patch.object(lesson_processor, "local_voice") as voice, patch.object(lesson_processor, "check_voices"):
            voice.return_value.create.return_value = (np.zeros(2400), 24000)
            self.assertEqual(self.upload().status_code, 200)
            info = self.client.get("/slides").json()
            self.assertEqual(info["status"], "ready", info)
            self.assertEqual(info["audio_ready"], 1)
            self.assertEqual([c.kwargs["voice"] for c in voice.return_value.create.call_args_list], ["af_heart"] * 3)
            self.assertEqual(self.client.post("/speech/1/male/0").status_code, 404)
            self.assertEqual(self.client.get("/resources/lesson/male").status_code, 404)
            with TestClient(app) as other:
                self.assertEqual(other.get("/videos/lesson.mp4").status_code, 404)
            video = self.client.get("/videos/lesson.mp4")
            self.assertIn(b"ftyp", video.content[:20])
            self.assertEqual(self.client.get("/resources/lesson").content, video.content)
            self.assertEqual(voice.return_value.create.call_count, 3)

    def test_workflow(self):
        self.assertEqual(self.upload().status_code, 200)
        self.assertEqual(self.client.get("/slides").json()["status"],"ready")
        self.assertEqual(self.client.get("/slides/1/analysis").json()["analysis"]["title"],"Numbers")
        self.assertIn("1 + 1 = 2", self.client.get("/resources/notes").text)
        self.assertTrue(self.client.get("/resources/source").content.startswith(b"%PDF"))
        self.assertEqual(len(self.client.post("/suggestions",json={"slide_id":1}).json()["suggestions"]), 3)
        self.assertEqual(len(self.client.post("/quiz",json={"slide_id":1}).json()["quiz"]), 5)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.upload().status_code,429)
        with TestClient(app) as other:
            for url in ("/resources/notes", "/resources/source", "/resources/lesson"):
                self.assertEqual(other.get(url).status_code, 404)
            self.assertEqual(other.get("/slides").json()["slides"], [])
            self.assertEqual(other.get("/videos/slide_1_male.mp4").status_code, 404)
            self.assertEqual(other.get("/slides/slide_1.png").status_code, 404)
        self.assertEqual(self.client.get("/slides/sample.pdf").status_code,404)
        self.assertEqual(self.client.get("/static/.env").status_code,404)
        for _ in range(5):
            answer=self.client.post("/chat",json={"slide_id":1,"message":"Help"})
            self.assertIn('"token": "Hi"',answer.text)
        self.assertEqual(len(self.calls),2)
        self.assertEqual(self.client.post("/chat",json={"slide_id":1,"message":"Help"}).status_code,429)

    def test_notes_pdf_and_quiz_retake(self):
        import pypdfium2 as pdfium
        self.assertEqual(self.upload(pdf(2)).status_code, 200)
        path = next((self.root / "jobs").glob("*/analysis/slide_1.json"))
        lesson = json.loads(path.read_text(encoding="utf8"))
        lesson["title"] = r'**Counting** \<draw tool="highlight" />'
        lesson["code_snippet"] = "print(42)"
        lesson["questions"] = [dict(QUIZ, question=f"**Count** {i}? <draw tool=\"text\" />",
                                    correct_index=i % 4) for i in range(8)]
        path.write_text(json.dumps(lesson), encoding="utf8")
        self.assertEqual(self.client.get("/slides/1/analysis").json()["analysis"]["title"], "Counting")
        for suffix, pages in [("?slide_id=1", 1), ("", 2)]:
            res = self.client.get("/resources/notes.pdf" + suffix)
            self.assertEqual(res.headers["content-type"], "application/pdf")
            self.assertIn("attachment", res.headers["content-disposition"])
            with pdfium.PdfDocument(res.content) as doc:
                self.assertEqual(len(doc), pages)
                text = doc[0].get_textpage().get_text_bounded()
                self.assertIn("Counting", text)
                self.assertIn("print(42)", text)
                self.assertNotIn("draw", text)
        with TestClient(app) as other:
            self.assertEqual(other.get("/resources/notes.pdf").status_code, 404)
        for count in (8, 6):
            lesson["questions"] = lesson["questions"][:count]
            path.write_text(json.dumps(lesson), encoding="utf8")
            previous = []
            for _ in range(8):
                quiz = self.client.post("/quiz", json={"slide_id": 1, "previous": previous}).json()["quiz"]
                prompts = [q["question"] for q in quiz]
                self.assertEqual(len(set(prompts)), 5)
                if previous:
                    self.assertEqual(len(set(prompts) - set(previous)), count - 5)
                previous = prompts
                for q in quiz:
                    self.assertNotIn("<draw", q["question"])
                    index = int(q["question"].split()[1].rstrip("?"))
                    self.assertEqual(q["options"][q["correct_index"]], QUIZ["options"][index % 4])

    @patch.object(config, "DAILY_CHATS", 10)
    def test_tutor_scope(self):
        self.assertEqual(self.upload(pdf(2)).status_code, 200)
        root = next((self.root / "jobs").glob("*/analysis"))
        for number, title in enumerate(["Earthquake safety", "Aftershocks"], 1):
            lesson = dict(LESSON, title=title, key_points=["Take cover"], definition="Shaking",
                          steps=[dict(step, board="Protect yourself") for step in LESSON["steps"]])
            (root / f"slide_{number}.json").write_text(json.dumps(lesson), encoding="utf8")

        def ask(text):
            response = self.client.post("/chat", json={"slide_id": 1, "message": text})
            self.assertEqual(response.status_code, 200)
            return "".join(json.loads(line[6:])["token"] for line in response.text.splitlines() if line)

        with patch.object(ai_provider, "chat_stream") as mock:
            for message in ["wht is a+b^2", "What is (a+b)²?", "expand (x + y)^2"]:
                self.assertIn("Earthquake safety", ask(message))
            mock.assert_not_called()

        async def reply(messages):
            payload = json.loads(messages[-1]["content"][0]["text"])
            self.assertEqual(payload["deck_topics"]["2"], "Aftershocks")
            output = {"Explain aftershocks": "RELATED|Smaller earthquakes can follow.",
                      "Give me a recipe": "OFF_TOPIC",
                      "Write an essay": "SLIDE 99|unrelated",
                      "Write a song": "unmarked answer"}[payload["student_question"]]
            for char in output:
                yield char

        with patch.object(ai_provider, "chat_stream", side_effect=reply):
            self.assertEqual(ask("Explain aftershocks"), "Smaller earthquakes can follow.")
            self.assertIn("outside this presentation", ask("Give me a recipe"))
            for question in ["Write an essay", "Write a song"]:
                reply_data = self.client.post("/chat", json={"slide_id": 1, "message": question})
                self.assertIn("error", reply_data.text)
                self.assertNotIn("outside this presentation", reply_data.text)
                self.assertNotIn('"token"', reply_data.text)

    def test_tutor_topics_beyond_explicit_slide_content(self):
        self.assertEqual(self.upload().status_code, 200)
        path = next((self.root / "jobs").glob("*/analysis/slide_1.json"))
        cases = [
            ("Post Earthquake Actions", "which device is used to detect eartquake?", "A seismometer records ground motion."),
            ("Post Earthquake Actions", "What are the layers of Earth?", "Earth has a crust, mantle and core."),
            ("Gravity", "What is its law?", "Newton's law describes the attraction between masses."),
        ]
        for title, message, answer in cases:
            path.write_text(json.dumps(dict(LESSON, title=title)), encoding="utf8")
            async def respond(messages):
                self.assertIn("general knowledge", messages[0]["content"])
                self.assertIn("RELATED|", messages[0]["content"])
                payload = json.loads(messages[-1]["content"][0]["text"])
                self.assertEqual(payload["deck_topics"]["1"], title)
                self.assertEqual(payload["student_question"], message)
                self.assertNotIn(answer, str(payload["lesson_notes"]))
                yield "REL"
                yield "ATED|" + answer
            with patch.object(ai_provider, "chat_stream", side_effect=respond):
                result = self.client.post("/chat", json={"slide_id": 1, "message": message})
                self.assertEqual(json.loads(result.text[6:])["token"], answer)

    def test_tutor_clean_stream_and_cache(self):
        self.assertEqual(self.upload().status_code, 200)
        question = {"slide_id": 1, "message": "Is hiding under a table safe during an earthquake?"}
        raw = ('Yes, if it is sturdy.\\\n\\\nCover your head and neck'
               r'\<draw tool="highlight" x="0.05" y="175" />'
               ' and hold on.<draw tool="arrow" />&lt;draw tool="text" /&gt;')
        expected = "Yes, if it is sturdy.\n\nCover your head and neck and hold on."

        async def reply(messages):
            self.assertNotIn("<draw", messages[0]["content"])
            self.assertIn("actual question first", messages[0]["content"])
            for char in "RELATED|" + raw:
                yield char

        with patch.object(ai_provider, "chat_stream", side_effect=reply) as provider:
            for _ in range(2):
                result = self.client.post("/chat", json=question)
                parts = [json.loads(line[6:])["token"] for line in result.text.splitlines() if line]
                self.assertEqual("".join(parts), expected)
            self.assertEqual(provider.call_count, 1)

    def test_tutor_preserves_code_and_math(self):
        from server import tutor_text
        import asyncio
        text = "If x < y and y > 0, try `C:\\notes`.\n```python\nx = 1 + \\\n2\n```"

        async def chunks():
            for char in text:
                yield char

        async def collect():
            return "".join([part async for part in tutor_text(chunks())])

        self.assertEqual(asyncio.run(collect()), text)

    def test_cloud_reading_for_image_only_pdf(self):
        image = Image.new("RGB", (680, 340), "white")
        ImageDraw.Draw(image).text((30, 120), "1 + 1 = 2", fill="black", font_size=50)
        buffer = io.BytesIO()
        image.save(buffer, format="PDF")
        reading = "Handout calculation: 1 + 1 = 2"
        with patch.dict(LESSON, image_reading=reading), \
                patch.object(lesson_processor, "write_audio"), \
                patch.object(lesson_processor, "compile_video",
                             side_effect=self.fake_video) as render:
            self.assertEqual(self.upload(buffer.getvalue()).status_code, 200)
        self.assertEqual(self.client.get("/slides").json()["status"], "ready")
        self.assertEqual(len(self.calls), 1)
        parts = json.loads(self.calls[0].content)["messages"][-1]["content"]
        self.assertIn('"current_page_text": ""', parts[0]["text"])
        self.assertIn("image_reading", parts[0]["text"])
        prefix, encoded = parts[1]["image_url"]["url"].split(",", 1)
        self.assertEqual(prefix, "data:image/png;base64")
        self.assertEqual(base64.b64decode(encoded), self.client.get("/slides/slide_1.png").content)
        render.assert_called_once()
        self.assertEqual(self.client.get("/slides/1/analysis").json()["analysis"]["image_reading"], reading)
        self.assertIn(reading, self.client.get("/resources/notes").text)
        self.assertEqual(len(self.calls), 1)
        self.client.post("/chat", json={"slide_id": 1, "message": "Explain the sum"})
        chat = json.loads(self.calls[-1].content)["messages"]
        self.assertIn(reading, chat[-1]["content"][0]["text"])
        self.assertNotIn(reading, chat[0]["content"])

    def test_wrapped_and_truncated_readings(self):
        def respond(request):
            return httpx.Response(200, json={"choices": [choice]})
        with patch.object(ai_provider, "client", side_effect=lambda:
                          httpx.AsyncClient(transport=httpx.MockTransport(respond))), \
                patch.object(lesson_processor, "write_audio"), \
                patch.object(lesson_processor, "compile_video", side_effect=self.fake_video):
            choice = {"finish_reason": "length", "message": {"content": '{"image_reading": "private'}}
            self.assertEqual(self.upload().status_code, 200)
            error = self.client.get("/slides").json()["error"]
            self.assertIn("cut off", error)
            self.assertNotIn("private", error)
            wrapped = json.dumps(dict(LESSON, image_reading=None))
            choice = {"message": {"content": "Here is the lesson.\n```json\n" + wrapped + "\n```"}}
            self.assertEqual(self.upload().status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")
            self.assertEqual(self.client.get("/slides/1/analysis").json()["analysis"]["image_reading"], "")

    def test_validation(self):
        self.assertEqual(self.upload(b"").status_code,422)
        self.assertEqual(self.upload(b"invalid").status_code,422)
        self.assertEqual(self.upload(pdf(21)).status_code,422)
        self.assertEqual(self.upload(b"abc", "doc.txt").status_code,415)
        with patch.object(config,"MAX_UPLOAD",20):
            self.assertEqual(self.upload().status_code,413)
        with patch.object(config,"OPENROUTER_MODEL","paid"):
            self.assertEqual(self.upload().status_code,503)
        with patch.object(config,"OPENROUTER_API_KEY",""):
            self.assertEqual(self.upload().status_code,503)
        self.assertFalse(self.calls)

    def test_render_lock(self):
        with FileLock(str(self.root/"render.lock")):
            self.assertEqual(self.upload().status_code,409)
        self.assertFalse(self.calls)

    def test_office_conflict_allows_next_upload(self):
        with FileLock(str(self.root / "office.lock")), patch("slide_exporter.find_office", return_value="office"):
            result = self.upload(pptx(), "deck.pptx")
        self.assertEqual(result.status_code, 409)
        self.assertIn("busy", result.json()["detail"])
        self.assertFalse(self.calls)
        self.assertEqual(self.upload().status_code, 200)

    def test_interrupted_worker_and_broken_session_recover(self):
        self.assertEqual(self.upload(pdf(2)).status_code, 200)
        job = next((self.root / "jobs").iterdir())
        lesson_processor.set_status(job, "processing")
        with FileLock(str(job / "worker.lock")):
            self.assertEqual(self.client.get("/slides").json()["status"], "processing")
            self.assertEqual(self.client.post("/resume").status_code, 409)
        (self.root / "fresh-session").touch()
        with TestClient(app) as other:
            self.assertEqual(other.post("/resume").status_code, 404)
        with FileLock(str(self.root / "render.lock")):
            self.assertEqual(self.client.post("/resume").status_code, 409)
        for path, broken in [(None, None), ("status.json", b"{"), ("status.json", None),
                             ("videos/lesson.json", b"["), ("videos/lesson.json", b"[]"),
                             ("videos/lesson.json", b'[{"slide":1}]'),
                             ("videos/lesson.mp4", b""), ("videos/lesson.mp4", b"1234ftypbad")]:
            with self.subTest(path=path, broken=broken):
                if path:
                    if broken is None:
                        (job / path).unlink()
                    else:
                        (job / path).write_bytes(broken)
                info = self.client.get("/slides").json()
                self.assertTrue(info["can_resume"])
                self.assertEqual(info["status"], "failed")
                self.assertEqual(self.client.get("/videos/lesson.mp4").status_code, 409)
                self.assertEqual(self.client.post("/resume").status_code, 200)
                self.assertEqual(self.client.get("/slides").json()["status"], "ready")
        self.assertEqual(len(self.calls), 2)
        self.assertEqual(self.client.post("/resume").status_code, 409)
        (job / "analysis/slide_2.json").write_bytes(b"{")
        self.assertEqual(self.client.get("/slides").json()["retry_slide"], 2)
        self.assertEqual(self.client.post("/resume").status_code, 200)
        self.assertEqual(self.client.get("/slides").json()["status"], "ready")
        self.assertEqual(len(self.calls), 3)

    def test_incomplete_slide_retry_then_resume(self):
        from services import cloud_reader
        from services.usage import IncompleteLesson
        with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-key",
                            GEMINI_MODEL="gemini-3.5-flash-lite", GEMINI_BATCH_SIZE=2), \
                patch.object(cloud_reader, "read_and_teach_batch", return_value=[LESSON, {}]) as batch, \
                patch.object(cloud_reader, "read_and_teach",
                             side_effect=[LESSON, IncompleteLesson("truncated"), {}, LESSON]) as solo:
            self.assertEqual(self.upload(pdf(3)).status_code, 200)
            info = self.client.get("/slides").json()
            self.assertTrue(info["can_resume"])
            self.assertEqual(info["retry_slide"], 3)
            self.assertEqual(info["notes_ready"], 2)
            self.assertEqual(self.client.post("/resume").status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")
            self.assertEqual(batch.await_count, 1)
            self.assertEqual([c.args[0].stem for c in solo.await_args_list],
                             ["slide_1", "slide_3", "slide_3", "slide_3"])

    def test_incomplete_slide_recovers_automatically(self):
        from services import cloud_reader
        with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-key",
                            GEMINI_MODEL="gemini-3.5-flash-lite"), \
                patch.object(cloud_reader, "read_and_teach", side_effect=[{}, LESSON]) as solo:
            self.assertEqual(self.upload().status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")
            self.assertEqual(solo.await_count, 2)

    def test_reuse_unaffected_chapters(self):
        from services import notes_video
        original = notes_video.encode_chapter_video
        with patch.object(notes_video, "encode_chapter_video", wraps=original) as encode, \
                patch.object(lesson_processor, "local_voice") as voice, patch.object(lesson_processor, "check_voices"):
            import numpy as np
            voice.return_value.create.return_value = (np.ones(2400) * .2, 24000)
            def fail_second(lesson, durations, visual, target):
                if target.stem == "chapter_002":
                    raise ServiceError("Simulated video failure")
                return original(lesson, durations, visual, target)

            encode.side_effect = fail_second
            self.assertEqual(self.upload(pdf(3)).status_code, 200)
            info = self.client.get("/slides").json()
            self.assertEqual(info["retry_slide"], 2)
            self.assertTrue(info["can_resume"])
            job = next((self.root / "jobs").iterdir())
            self.assertEqual(len(list(job.glob("videos/chapters/*.mp4"))), 2)
            self.assertEqual(encode.call_count, 3)
            self.assertEqual(voice.return_value.create.call_count, 9)
            encode.side_effect = None
            encode.reset_mock()
            self.assertEqual(self.client.post("/resume").status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")
            self.assertEqual(encode.call_count, 1)
            self.assertEqual(encode.call_args.args[-1].stem, "chapter_002")
            self.assertEqual(voice.return_value.create.call_count, 9)
            # Old recordings from before checkpointing used a fixed 400 ms pause.
            (job / "videos/chapters/chapter_001.json").unlink()
            (job / "videos/chapters/chapter_002.mp4").write_bytes(b"broken")
            (job / "videos/lesson.json").write_bytes(b"")
            self.assertEqual(self.client.post("/resume").status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")
            self.assertEqual(voice.return_value.create.call_count, 9)
            self.assertEqual(encode.call_count, 3)
            (job / "audio/slide_2_female.wav").write_bytes(b"truncated")
            (job / "videos/lesson.mp4").write_bytes(b"")
            self.assertEqual(self.client.post("/resume").status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")
            self.assertEqual(encode.call_count, 4)
            self.assertEqual(voice.return_value.create.call_count, 12)
            self.assertEqual(len(self.calls), 3)

    def test_budget(self):
        for _ in range(30):
            check_usage(ai=1, commit=True)
        with self.assertRaises(ServiceError):
            check_usage(ai=1, commit=True)
        self.assertEqual(self.upload().status_code,429)

    def test_personal_mode(self):
        # Previously exhausted quotas must not block a private session.
        check_usage(ai=config.DAILY_AI_CALLS, commit=True)
        with patch.multiple(config, PERSONAL_MODE=True, MAX_UPLOAD=20), \
                patch.object(lesson_processor, "write_audio"), \
                patch.object(lesson_processor, "compile_video", side_effect=self.fake_video):
            self.assertEqual(self.upload().status_code, 200)
            self.assertEqual(self.upload(pdf(21)).status_code, 422)
            self.assertEqual(self.upload(pdf(20)).status_code, 200)
            progress = self.client.get("/slides").json()
            self.assertEqual(progress["status"], "ready")
            self.assertEqual(progress["slides"], [f"slide_{i}.png" for i in range(1, 21)])
            self.assertEqual(self.client.post("/quiz", json={"slide_id": 12}).status_code, 200)
            for i in range(20):
                result = self.client.post("/chat", json={"slide_id": 12, "message": f"Help {i}"})
                self.assertIn('"token": "Hi"', result.text)
            self.assertEqual(len(self.calls), 41)
        with self.assertRaises(ServiceError):
            check_usage(ai=1)

    def test_personal_busy_provider_uses_free_router(self):
        attempts = []
        def respond(request):
            body = json.loads(request.content)
            attempts.append(body["model"])
            self.assertEqual(set(body["provider"]["max_price"].values()), {0})
            if body["model"] != "openrouter/free":
                return httpx.Response(429, json={"error": {"metadata": {"provider_code": 429}}})
            if body["stream"]:
                return httpx.Response(200, text='data: {"choices":[{"delta":{"content":"RELATED|Hi"}}]}\n\ndata: [DONE]\n\n')
            return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(LESSON)}}]})
        with patch.object(config, "PERSONAL_MODE", True), \
                patch.object(ai_provider, "client", side_effect=lambda:
                             httpx.AsyncClient(transport=httpx.MockTransport(respond))), \
                patch.object(ai_provider.asyncio, "sleep", new_callable=AsyncMock), \
                patch.object(lesson_processor, "write_audio"), patch.object(lesson_processor, "compile_video", side_effect=self.fake_video):
            self.assertEqual(self.upload().status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")
            answer = self.client.post("/chat", json={"slide_id": 1, "message": "Help"})
            self.assertIn('"token": "Hi"', answer.text)
            self.assertEqual(attempts, [config.OPENROUTER_MODEL, "openrouter/free"] * 2)

    def test_personal_account_and_provider_limits(self):
        for source, expected in (("openrouter_free_tier_per_day", 1),
                                 ("openrouter_free_tier_per_minute", 1),
                                 ("upstream_provider_shared_pool", 2)):
            calls = []
            def respond(request):
                calls.append(request)
                return httpx.Response(429, json={"error": {"metadata": {"limit_source": source}}})
            with patch.object(config, "PERSONAL_MODE", True), \
                    patch.object(ai_provider.asyncio, "sleep", new_callable=AsyncMock), \
                    patch.object(ai_provider, "client", side_effect=lambda:
                                 httpx.AsyncClient(transport=httpx.MockTransport(respond))):
                self.assertEqual(self.upload().status_code, 200)
                self.assertEqual(self.client.get("/slides").json()["status"], "failed")
                self.assertEqual(len(calls), expected)

    def test_failure_and_retry(self):
        with patch.object(ai_provider, "generate_json",side_effect=ServiceError("Rate limited",429)):
            for _ in range(2):
                self.assertEqual(self.upload().status_code,200)
                self.assertEqual(self.client.get("/slides").json()["status"],"failed")

    def test_first_slide_throttled(self):
        def busy(request):
            return httpx.Response(429, json={"error": {"metadata": {"provider_code": 429}}})
        with patch.object(ai_provider, "client", side_effect=lambda:
                          httpx.AsyncClient(transport=httpx.MockTransport(busy))):
            self.assertEqual(self.upload(pdf(2)).status_code, 200)
            info = self.client.get("/slides").json()
            self.assertEqual(info["status"], "failed")
            self.assertIn("provider is busy", info["error"])
            self.assertEqual(info["videos"], [])
            check_usage(ai=config.DAILY_AI_CALLS - 1)
            self.assertEqual(self.upload().status_code, 200)

    def check_media(self):
        info=self.client.get("/slides").json()
        self.assertEqual(info["status"],"ready",info)
        self.assertEqual(info["videos"], ["lesson.mp4"])
        self.assertEqual(info["audio_ready"], 1)
        for name in info["videos"]:
            self.assertIn(b"ftyp",self.client.get("/videos/"+name).content[:20])
            self.assertEqual(self.client.get("/videos/"+name, headers={"Range":"bytes=0-10"}).status_code,206)
        self.assertEqual(len(self.calls),1)
        import numpy as np
        details = self.client.get("/slides/1/analysis").json()
        self.assertEqual(len(details["analysis"]["steps"]), 3)
        self.assertIn("Add one more.", details["transcript"])
        self.assertEqual(self.client.get("/resources/lesson").status_code, 200)
        for video in (self.root/"jobs").glob("*/videos/lesson.mp4"):
            starts = [item["start"] for item in info["timeline"]]
            self.assertTrue(0 == starts[0] < starts[1] < starts[2])
            first, second = check_video(self, video, 1, 0.001, (0.1, (starts[1]+starts[2])/2))
            self.assertGreater(np.abs(first - second).mean(), 5)

    def test_gemini_provider_lesson_and_chat(self):
        from types import SimpleNamespace
        recorded = []

        class FakeStream:
            def __init__(self, events):
                self._events = list(events)

            def __aiter__(self):
                return self

            async def __anext__(self):
                if not self._events:
                    raise StopAsyncIteration
                return self._events.pop(0)

        class FakeInteractions:
            async def create(self, **kwargs):
                recorded.append(kwargs)
                if kwargs.get("stream"):
                    return FakeStream([
                        SimpleNamespace(event_type="step.delta", delta=SimpleNamespace(type="thought_summary", text="thinking")),
                        SimpleNamespace(event_type="step.delta", delta=SimpleNamespace(type="text", text="RELATED|Hello ")),
                        SimpleNamespace(event_type="step.delta", delta=SimpleNamespace(type="text", text="Gemini")),
                        SimpleNamespace(event_type="interaction.completed"),
                    ])
                return SimpleNamespace(status="completed", output_text=json.dumps(LESSON))

        class FakeAio:
            interactions = FakeInteractions()

            async def __aenter__(self):
                return self

            async def __aexit__(self, *args):
                return False

        fake_client = SimpleNamespace(aio=FakeAio())
        with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-gemini-key",
                            GEMINI_MODEL="gemini-3.5-flash-lite", GEMINI_THINKING_LEVEL=""), \
                patch.object(ai_provider, "gemini_client", return_value=fake_client):
            self.assertEqual(self.upload().status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")
            self.assertEqual(self.client.get("/slides/1/analysis").json()["analysis"]["title"], "Numbers")
            lesson_call = recorded[0]
            self.assertEqual(lesson_call["model"], "gemini-3.5-flash-lite")
            self.assertFalse(lesson_call["store"])
            self.assertEqual(lesson_call["response_format"]["mime_type"], "application/json")
            self.assertIn("schema", lesson_call["response_format"])
            self.assertEqual(lesson_call["input"][1]["type"], "image")
            self.assertEqual(lesson_call["input"][1]["mime_type"], "image/png")
            gen_cfg = lesson_call["generation_config"]
            for deprecated in ("temperature", "top_p", "top_k"):
                self.assertNotIn(deprecated, gen_cfg)
            self.assertEqual(gen_cfg["thinking_level"], "minimal")

            chat = self.client.post("/chat", json={
                "slide_id": 1,
                "message": "Why does 1 + 1 = 2?",
                "history": [{"role": "user", "content": "Hi"}, {"role": "assistant", "content": "Hello!"}],
            })
            self.assertEqual(chat.status_code, 200)
            self.assertIn('"token": "Hello "', chat.text)
            self.assertIn('"token": "Gemini"', chat.text)
            chat_call = recorded[1]
            self.assertTrue(chat_call["stream"])
            self.assertFalse(chat_call["store"])
            self.assertEqual([step["type"] for step in chat_call["input"]], ["user_input", "model_output", "user_input"])
            self.assertEqual(chat_call["input"][-1]["content"][1]["type"], "image")

    def test_gemini_validation_and_errors(self):
        from types import SimpleNamespace
        from google.genai import errors as genai_errors

        with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="", GEMINI_MODEL="gemini-3.5-flash-lite"):
            self.assertEqual(self.upload().status_code, 503)
        with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-key", GEMINI_MODEL="gemini-2.5-flash"):
            self.assertEqual(self.upload().status_code, 503)

        for code, expected in ((401, 503), (429, 429), (500, 502)):
            class FailingInteractions:
                async def create(self, **kwargs):
                    resp = httpx.Response(code, headers={"Retry-After": "30"})
                    raise genai_errors.APIError(code, {"error": {"message": "private secret"}}, resp)

            class FailingAio:
                interactions = FailingInteractions()

                async def __aenter__(self):
                    return self

                async def __aexit__(self, *args):
                    return False

            with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-key",
                                GEMINI_MODEL="gemini-3.5-flash-lite"), \
                    patch.object(ai_provider, "gemini_client", return_value=SimpleNamespace(aio=FailingAio())), \
                    patch.object(ai_provider.asyncio, "sleep", new_callable=AsyncMock):
                self.assertEqual(self.upload().status_code, 200)
                info = self.client.get("/slides").json()
                self.assertEqual(info["status"], "failed")
                self.assertNotIn("private secret", info["error"])
                if code == 429:
                    self.assertIn("rate-limited", info["error"])
                elif code == 401:
                    self.assertIn("denied", info["error"])

    def test_concurrent_render_cloud_vs_local(self):
        import asyncio

        with patch.multiple(config, AI_PROVIDER="ollama", RENDER_CONCURRENCY=4):
            self.assertEqual(lesson_processor.render_concurrency(), 1)
        with patch.multiple(config, AI_PROVIDER="nvidia", RENDER_CONCURRENCY=4):
            self.assertEqual(lesson_processor.render_concurrency(), 1)
        with patch.multiple(config, AI_PROVIDER="gemini", RENDER_CONCURRENCY=4):
            self.assertEqual(lesson_processor.render_concurrency(), 4)

        events = []
        active = 0
        max_active = 0

        async def fake_prepare(job, number, text, context=""):
            nonlocal active, max_active
            events.append(("start", number))
            active += 1
            max_active = max(max_active, active)
            await asyncio.sleep(0.04)
            active -= 1
            events.append(("end", number))

        with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-key",
                            GEMINI_MODEL="gemini-3.5-flash-lite", RENDER_CONCURRENCY=3), \
                patch.object(lesson_processor, "prepare_script", side_effect=fake_prepare):
            self.assertEqual(self.upload(pdf(4)).status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")

        # Slide 1 finishes before slides 2..4 start; slides 2..4 overlap concurrently.
        self.assertEqual(events[:2], [("start", 1), ("end", 1)])
        self.assertGreaterEqual(max_active, 2)
        self.assertLessEqual(max_active, 3)

    def test_ordered_video(self):
        import numpy as np
        with patch.object(lesson_processor, "local_voice") as voice, patch.object(lesson_processor, "check_voices"):
            voice.return_value.create.return_value = (np.zeros(2400), 24000)
            self.assertEqual(self.upload(pdf(2)).status_code, 200)
            info = self.client.get("/slides").json()
            self.assertEqual(info["status"], "ready", info)
            self.assertEqual([c["slide"] for c in info["timeline"]], [1,1,1,2,2,2])
            self.assertEqual([c["start"] for c in info["timeline"]], [0,.5,1,1.5,2,2.5])
            self.assertEqual(info["videos"], ["lesson.mp4"])
            self.assertEqual(voice.return_value.create.call_count, 6)
            self.assertEqual(self.client.get("/videos/lesson.mp4", headers={"Range":"bytes=0-10"}).status_code,206)
            job = next((self.root / "jobs").iterdir())
            lesson_processor.set_status(job, "processing")
            self.assertEqual(self.client.get("/slides").json()["videos"], [])
            self.assertEqual(self.client.get("/resources/lesson").status_code, 409)
            self.assertEqual(self.client.get("/videos/lesson.mp4").status_code, 409)

    def test_gemini_tts_and_parallel_video_pipeline(self):
        import asyncio
        from types import SimpleNamespace
        import numpy as np
        import soundfile as sf

        tone = (np.sin(2 * np.pi * 440 * np.arange(2400) / 24000) * 12000).astype(np.int16)
        wav_buf = io.BytesIO()
        sf.write(wav_buf, tone, 24000, format="WAV", subtype="PCM_16")
        encoded_wav = base64.b64encode(wav_buf.getvalue()).decode("ascii")

        tts_calls = []
        tts_active = 0
        max_tts_active = 0

        class FakeLessonInteractions:
            async def create(self, **kwargs):
                return SimpleNamespace(status="completed", output_text=json.dumps(LESSON))

        class FakeLessonAio:
            interactions = FakeLessonInteractions()
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False

        class FakeTtsInteractions:
            async def create(self, **kwargs):
                nonlocal tts_active, max_tts_active
                tts_calls.append(kwargs)
                tts_active += 1
                max_tts_active = max(max_tts_active, tts_active)
                await asyncio.sleep(0.04)
                tts_active -= 1
                return SimpleNamespace(
                    status="completed",
                    output_audio=SimpleNamespace(data=encoded_wav, mime_type="audio/wav"),
                )

        class FakeTtsAio:
            interactions = FakeTtsInteractions()
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False

        with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-gemini-key",
                            GEMINI_MODEL="gemini-3.5-flash-lite", TTS_PROVIDER="gemini",
                            GEMINI_TTS_MODEL="gemini-3.8-flash-lite-tts", GEMINI_TTS_VOICE="Kore",
                            RENDER_CONCURRENCY=3, TTS_CONCURRENCY=4, VIDEO_CONCURRENCY=2), \
                patch.object(ai_provider, "gemini_client", return_value=SimpleNamespace(aio=FakeLessonAio())), \
                patch.object(ai_provider, "gemini_tts_client", return_value=SimpleNamespace(aio=FakeTtsAio())):
            self.assertEqual(ai_provider.tts_provider(), "gemini")
            self.assertEqual(self.upload(pdf(2)).status_code, 200)
            info = self.client.get("/slides").json()
            self.assertEqual(info["status"], "ready", info)
            self.assertEqual(info["videos"], ["lesson.mp4"])
            self.assertEqual([c["slide"] for c in info["timeline"]], [1, 1, 1, 2, 2, 2])
            self.assertEqual([c["start"] for c in info["timeline"]], [0, 0.5, 1.0, 1.5, 2.0, 2.5])
            self.assertEqual(len(tts_calls), 6)
            self.assertGreaterEqual(max_tts_active, 2)
            first_tts = tts_calls[0]
            self.assertEqual(first_tts["model"], "gemini-3.8-flash-lite-tts")
            self.assertFalse(first_tts["store"])
            self.assertEqual(first_tts["response_format"]["mime_type"], "audio/wav")
            self.assertEqual(first_tts["response_format"]["sample_rate"], 24000)
            self.assertEqual(first_tts["generation_config"]["speech_config"], [{"voice": "Kore"}])
            video_resp = self.client.get("/videos/lesson.mp4")
            self.assertEqual(video_resp.status_code, 200)
            self.assertIn(b"ftyp", video_resp.content[:20])

    def test_gemini_batching_and_fallback(self):
        from types import SimpleNamespace

        recorded = []
        fail_batch = False

        class BatchInteractions:
            async def create(self, **kwargs):
                recorded.append(kwargs)
                schema = kwargs["response_format"]["schema"]
                if "lessons" in schema.get("properties", {}):
                    if fail_batch:
                        return SimpleNamespace(status="completed", output_text='{"lessons": [{"title": "bad"}]}')
                    count = schema["properties"]["lessons"]["minItems"]
                    return SimpleNamespace(status="completed", output_text=json.dumps({"lessons": [LESSON] * count}))
                return SimpleNamespace(status="completed", output_text=json.dumps(LESSON))

        class BatchAio:
            interactions = BatchInteractions()
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False

        with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-key",
                            GEMINI_MODEL="gemini-3.5-flash-lite", GEMINI_BATCH_SIZE=2,
                            RENDER_CONCURRENCY=4, PERSONAL_MODE=True), \
                patch.object(ai_provider, "gemini_client", return_value=SimpleNamespace(aio=BatchAio())):
            # 3 slides = 1 solo (slide 1) + 1 batch (slides 2 & 3) = 2 Gemini calls total.
            self.assertEqual(self.upload(pdf(3)).status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")
            self.assertEqual(len(recorded), 2)
            batch_images = [p for p in recorded[1]["input"] if p.get("type") == "image"]
            self.assertEqual(len(batch_images), 2)

            # When a batch fails validation, StudySync falls back to 1-slide calls cleanly.
            recorded.clear()
            fail_batch = True
            self.assertEqual(self.upload(pdf(3)).status_code, 200)
            self.assertEqual(self.client.get("/slides").json()["status"], "ready")
            self.assertEqual(len(recorded), 4)  # slide 1 solo + 1 failed batch + 2 solo fallbacks

    def test_gemini_interactions_sdk_errors_and_timeout_fallback(self):
        from types import SimpleNamespace
        from google.genai import _interactions_errors as ie

        req = httpx.Request("POST", "https://generativelanguage.googleapis.com/v1/interactions")

        # 1. Interactions SDK RateLimitError / APIConnectionError / InternalServerError must be retried and mapped to ServiceError.
        for exc_factory, expected_substr in (
            (lambda: ie.RateLimitError("429", response=httpx.Response(429, request=req, headers={"Retry-After": "10"}), body={}), "rate-limited"),
            (lambda: ie.APIConnectionError(message="drop", request=req), "could not reach Gemini"),
            (lambda: ie.InternalServerError("503", response=httpx.Response(503, request=req), body={}), "temporarily unavailable"),
        ):
            calls = [0]

            class FailingInteractions:
                async def create(self, **kwargs):
                    calls[0] += 1
                    raise exc_factory()

            class FailingAio:
                interactions = FailingInteractions()
                async def __aenter__(self): return self
                async def __aexit__(self, *args): return False

            with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-key",
                                GEMINI_MODEL="gemini-3.5-flash-lite", PERSONAL_MODE=True), \
                    patch.object(ai_provider, "gemini_client", return_value=SimpleNamespace(aio=FailingAio())), \
                    patch.object(ai_provider.asyncio, "sleep", new_callable=AsyncMock):
                self.assertEqual(self.upload().status_code, 200)
                info = self.client.get("/slides").json()
                self.assertEqual(info["status"], "failed")
                self.assertIn(expected_substr, info["error"])
                self.assertNotIn("Voice or video rendering failed.", info["error"])
                self.assertEqual(calls[0], 3)

        # 2. A 2-slide batch APITimeoutError falls back to solo 1-slide calls and completes the deck.
        batch_calls = []

        class TimeoutBatchInteractions:
            async def create(self, **kwargs):
                schema = kwargs["response_format"]["schema"]
                is_batch = "lessons" in schema.get("properties", {})
                batch_calls.append(is_batch)
                if is_batch:
                    raise ie.APITimeoutError(request=req)
                return SimpleNamespace(status="completed", output_text=json.dumps(LESSON))

        class TimeoutBatchAio:
            interactions = TimeoutBatchInteractions()
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False

        with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-key",
                            GEMINI_MODEL="gemini-3.5-flash-lite", GEMINI_BATCH_SIZE=2,
                            RENDER_CONCURRENCY=4, PERSONAL_MODE=True), \
                patch.object(ai_provider, "gemini_client", return_value=SimpleNamespace(aio=TimeoutBatchAio())), \
                patch.object(ai_provider.asyncio, "sleep", new_callable=AsyncMock):
            self.assertEqual(self.upload(pdf(3)).status_code, 200)
            info = self.client.get("/slides").json()
            self.assertEqual(info["status"], "ready", info)
            self.assertEqual(batch_calls, [False, True, False, False])

        # 3. Oversized (>512 KB) slide PNGs compress to JPEG; tiny PNGs stay PNG.
        import numpy as np
        from PIL import Image
        rng = np.random.default_rng(0)
        noisy = Image.fromarray(rng.integers(0, 255, (720, 1280, 3), dtype=np.uint8))
        big_png = self.root / "big.png"
        noisy.save(big_png, compress_level=1)
        self.assertGreater(big_png.stat().st_size, 512 * 1024)
        kind, _ = ai_provider._encode_image(big_png)
        self.assertEqual(kind, "jpeg")

    def test_gemini_rpm_pacer(self):
        import asyncio

        slept = []
        clock = [100.0]

        async def fake_sleep(seconds):
            slept.append(seconds)
            clock[0] += seconds

        ai_provider.reset_gemini_rpm()
        with patch.object(config, "GEMINI_RPM", 2), \
                patch.object(ai_provider.time, "monotonic", side_effect=lambda: clock[0]), \
                patch.object(ai_provider.asyncio, "sleep", side_effect=fake_sleep):
            async def run():
                await ai_provider.wait_gemini_rpm()
                await ai_provider.wait_gemini_rpm()
                await ai_provider.wait_gemini_rpm()
            asyncio.run(run())
        self.assertEqual(len(slept), 1)
        self.assertAlmostEqual(slept[0], 60.5, places=1)
        ai_provider.reset_gemini_rpm()

    def test_piper_tts_and_parallel_video_pipeline(self):
        from types import SimpleNamespace

        class FakeLessonInteractions:
            async def create(self, **kwargs):
                schema = kwargs["response_format"]["schema"]
                if "lessons" in schema.get("properties", {}):
                    count = schema["properties"]["lessons"]["minItems"]
                    return SimpleNamespace(status="completed", output_text=json.dumps({"lessons": [LESSON] * count}))
                return SimpleNamespace(status="completed", output_text=json.dumps(LESSON))

        class FakeLessonAio:
            interactions = FakeLessonInteractions()
            async def __aenter__(self): return self
            async def __aexit__(self, *args): return False

        with patch.multiple(config, AI_PROVIDER="gemini", GEMINI_API_KEY="test-key",
                            GEMINI_MODEL="gemini-3.5-flash-lite", TTS_PROVIDER="piper",
                            PIPER_VOICE="en_US-lessac-medium", GEMINI_BATCH_SIZE=2,
                            TTS_CONCURRENCY=2, VIDEO_CONCURRENCY=2), \
                patch.object(ai_provider, "gemini_client", return_value=SimpleNamespace(aio=FakeLessonAio())):
            self.assertEqual(ai_provider.tts_provider(), "piper")
            self.assertEqual(self.upload(pdf(2)).status_code, 200)
            info = self.client.get("/slides").json()
            self.assertEqual(info["status"], "ready", info)
            self.assertEqual(info["videos"], ["lesson.mp4"])
            self.assertEqual([c["slide"] for c in info["timeline"]], [1, 1, 1, 2, 2, 2])
            video = next((self.root / "jobs").glob("*/videos/lesson.mp4"))
            check_video(self, video, 2, 0.01)

    def test_slide_figures_filter_and_multi_visual_rendering(self):
        from collections import Counter
        from pypdfium2 import raw
        from services import notes_video, render_cache, slide_figures
        from services.vision_analyzer import Lesson

        # Repeated edge-touching template tiles and repeated master ribbons are filtered out,
        # while a unique interior diagram is preserved.
        template_tile = (raw.FPDF_PAGEOBJ_IMAGE, (104, 0, 250, 251))
        repeated_ribbon = [(raw.FPDF_PAGEOBJ_PATH, (860, 200, 995, 290)), (raw.FPDF_PAGEOBJ_PATH, (870, 240, 995, 380))]
        unique_diagram = [
            (raw.FPDF_PAGEOBJ_PATH, (200, 250, 480, 480)),
            (raw.FPDF_PAGEOBJ_PATH, (240, 290, 460, 460)),
            (raw.FPDF_PAGEOBJ_TEXT, (260, 485, 390, 520)),
        ]
        pages = [
            [template_tile] + repeated_ribbon,
            [template_tile] + repeated_ribbon + unique_diagram,
            [template_tile] + repeated_ribbon,
        ]
        freq = Counter(
            (kind, slide_figures._quantize(box))
            for objs in pages
            for kind, box in {(k, b) for k, b in objs if k != raw.FPDF_PAGEOBJ_TEXT}
        )
        gfreq = Counter()
        for objs in pages:
            groups, _, _ = slide_figures._page_parts(objs, freq, len(pages))
            for qbox in {slide_figures._quantize(box) for box, _ in groups}:
                gfreq[qbox] += 1

        self.assertEqual(slide_figures._regions(pages[0], freq, len(pages), gfreq), [])
        kept = slide_figures._regions(pages[1], freq, len(pages), gfreq)
        self.assertEqual(len(kept), 1)
        self.assertGreaterEqual(kept[0][0], 200)
        self.assertLessEqual(kept[0][2], 480)

        # Multi-figure slides distribute figures across steps and cache/invalidate cleanly.
        fig1_path = self.root / "fig1.png"
        fig2_path = self.root / "fig2.png"
        im1 = Image.new("RGB", (320, 220), "#103060")
        ImageDraw.Draw(im1).line((20, 20, 300, 200), fill="#ffffff", width=8)
        im1.save(fig1_path)
        im2 = Image.new("RGB", (320, 220), "#602010")
        ImageDraw.Draw(im2).rectangle((40, 40, 280, 180), outline="#ffee00", width=8)
        im2.save(fig2_path)

        lesson = Lesson.model_validate(LESSON)
        figs = [
            slide_figures.Figure(fig1_path, "Slide 1", (0, 0, 320, 220), 1, "slide"),
            slide_figures.Figure(fig2_path, "Slide 1", (0, 0, 320, 220), 1, "slide"),
        ]
        self.assertEqual(len(notes_video._normalize_visuals(figs)), 2)
        self.assertEqual(notes_video._step_visual(notes_video._normalize_visuals(figs), 0)[0], fig1_path)
        self.assertEqual(notes_video._step_visual(notes_video._normalize_visuals(figs), 1)[0], fig2_path)
        self.assertIsNone(notes_video._step_visual(notes_video._normalize_visuals(figs), 2))
        frames0 = list(notes_video.stages(lesson, 0, im1, "Slide 1"))
        self.assertEqual(len(frames0), 4)
        self.assertEqual(frames0[-1][1].size, (1280, 720))

        # Chapter cache signature includes figures so adding/changing figures triggers re-encode.
        job = self.root / "cache_job"
        (job / "audio").mkdir(parents=True)
        (job / "videos" / "chapters").mkdir(parents=True)
        import numpy as np, soundfile as sf
        sf.write(job / "audio" / "slide_1_female.wav", np.ones(7200, dtype=np.int16) * 500, 24000)
        ch = render_cache.Chapter(job, 1, lesson, "piper/en_US-lessac-medium", figures=figs)
        ch.save_audio([0.1, 0.1, 0.1])
        ch.encode(lesson, [0.1, 0.1, 0.1])
        self.assertTrue(ch.clip.is_file())
        self.assertEqual(len(ch.data["visual"]), 2)

    def test_web_figures_wikimedia_fallback_and_precedence(self):
        import asyncio
        import numpy as np
        from services import slide_figures, web_figures
        from services.vision_analyzer import Lesson

        # Skip non-educational meta/template slides completely.
        meta_lesson = Lesson.model_validate({**LESSON, "title": "Template Usage Guidelines"})
        self.assertFalse(web_figures.should_search(meta_lesson))
        conc_lesson = Lesson.model_validate({**LESSON, "title": "Drawing Conclusions"})
        self.assertFalse(web_figures.should_search(conc_lesson))

        # Transparent RGBA diagram should be composited cleanly onto white, never black.
        rgba = Image.new("RGBA", (420, 300), (0, 0, 0, 0))
        d = ImageDraw.Draw(rgba)
        d.line((40, 150, 380, 150), fill=(0, 0, 0, 255), width=6)
        d.ellipse((170, 110, 250, 190), outline=(0, 0, 0, 255), width=6)
        png_buf = io.BytesIO()
        rgba.save(png_buf, "PNG")
        png_bytes = png_buf.getvalue()
        norm = web_figures._normalize_image(png_bytes)
        self.assertIsNotNone(norm)
        self.assertEqual(norm.getpixel((2, 2)), (255, 255, 255))

        # Mock Wikimedia Commons API: includes restricted license, 0-usage crank file, and valid CC0 SVG.
        api_hits = []
        def wiki_handler(request: httpx.Request):
            if request.url.host == "commons.wikimedia.org":
                api_hits.append(request.url.params.get("gsrsearch", ""))
                return httpx.Response(200, json={
                    "query": {
                        "pages": [
                            {
                                "title": "File:Restricted gravity diagram.png",
                                "imageinfo": [{
                                    "mime": "image/png", "thumbwidth": 800, "thumbheight": 500,
                                    "thumburl": "https://thumb.wikimedia.org/restricted.png",
                                    "extmetadata": {"LicenseShortName": {"value": "CC BY-NC 4.0"}},
                                }],
                                "globalusage": [{"wiki": "en.wikipedia.org", "title": "Gravity"}],
                            },
                            {
                                "title": "File:Unreviewed gravity crank.png",
                                "imageinfo": [{
                                    "mime": "image/png", "thumbwidth": 800, "thumbheight": 500,
                                    "thumburl": "https://thumb.wikimedia.org/crank.png",
                                    "extmetadata": {"LicenseShortName": {"value": "CC0"}},
                                }],
                                "globalusage": [],
                            },
                            {
                                "title": "File:Newtonian gravity mass diagram.svg",
                                "imageinfo": [{
                                    "mime": "image/svg+xml", "thumbwidth": 800, "thumbheight": 560,
                                    "thumburl": "https://thumb.wikimedia.org/newton.png",
                                    "descriptionurl": "https://commons.wikimedia.org/wiki/File:Newtonian_gravity_mass_diagram.svg",
                                    "extmetadata": {
                                        "LicenseShortName": {"value": "CC0"},
                                        "Artist": {"value": "<a href='#'>Maschen</a>"},
                                        "ImageDescription": {"value": "Gravity field and mass diagram"},
                                    },
                                }],
                                "globalusage": [{"wiki": "en.wikipedia.org", "title": "Gravity"}],
                            },
                        ]
                    }
                })
            if request.url.host == "thumb.wikimedia.org" and request.url.path == "/newton.png":
                return httpx.Response(200, content=png_bytes)
            return httpx.Response(404)

        job = self.root / "web_fig_job"
        job.mkdir()
        grav_lesson = Lesson.model_validate({**LESSON, "title": "Gravity and Mass", "key_points": ["Mass produces gravity"]})

        async def run_web_checks():
            async with httpx.AsyncClient(transport=httpx.MockTransport(wiki_handler)) as client:
                used = set()
                fig = await web_figures.find_figure(job, 1, grav_lesson, client=client, used_titles=used)
                self.assertIsNotNone(fig)
                self.assertEqual(fig.source, "wikimedia")
                self.assertIn("Maschen", fig.credit)
                self.assertIn("CC0", fig.credit)
                self.assertTrue(fig.path.is_file())
                # Deduplication prevents a second slide from reusing the exact same Wikimedia file.
                fig_dup = await web_figures.find_figure(job, 2, grav_lesson, client=client, used_titles=used)
                self.assertIsNone(fig_dup)
                # Cached slide 1 loads immediately without extra API calls.
                prev = len(api_hits)
                cached = await web_figures.find_figure(job, 1, grav_lesson, client=client, used_titles=set())
                self.assertIsNotNone(cached)
                self.assertEqual(len(api_hits), prev)

            # Network failures degrade gracefully to None (never crashing render).
            def offline_handler(request):
                raise httpx.ConnectError("offline")
            async with httpx.AsyncClient(transport=httpx.MockTransport(offline_handler)) as offline_client:
                res = await web_figures.find_figure(job, 3, grav_lesson, client=offline_client, used_titles=set())
                self.assertIsNone(res)

        with patch.object(config, "WEB_FIGURES", True):
            asyncio.run(run_web_checks())

        # End-to-end precedence: Step 1 slide figure on slide 1 wins; Step 2 Wikimedia runs only on slide 2.
        slide1_fig = self.root / "s1_crop.png"
        im = Image.new("RGB", (320, 220), "#0a4a6e")
        ImageDraw.Draw(im).line((20, 20, 300, 200), fill="white", width=6)
        im.save(slide1_fig)
        step1_map = {1: [slide_figures.Figure(slide1_fig, "Slide 1", (0, 0, 320, 220), 1, "slide")]}
        step2_calls = []

        async def fake_find_figure(j, idx, lesson, client=None, used_titles=None):
            step2_calls.append(idx)
            p = j / "figures" / f"web_{idx:02}.png"
            p.parent.mkdir(exist_ok=True)
            im.save(p)
            return slide_figures.Figure(p, "Wikimedia Commons (CC0)", (), idx, "wikimedia")

        with patch.object(config, "WEB_FIGURES", True), \
                patch.object(lesson_processor.slide_figures, "extract_deck", return_value=step1_map), \
                patch.object(lesson_processor.web_figures, "find_figure", side_effect=fake_find_figure), \
                patch.object(lesson_processor, "local_voice") as voice, \
                patch.object(lesson_processor, "check_voices"):
            voice.return_value.create.return_value = (np.ones(2400) * .2, 24000)
            self.assertEqual(self.upload(pdf(2)).status_code, 200)
            info = self.client.get("/slides").json()
            self.assertEqual(info["status"], "ready", info)
            self.assertEqual(step2_calls, [2])
            up_job = next(p for p in (self.root / "jobs").iterdir() if p.is_dir())
            meta1 = json.loads((up_job / "videos/chapters/chapter_001.json").read_text("utf-8"))
            meta2 = json.loads((up_job / "videos/chapters/chapter_002.json").read_text("utf-8"))
            self.assertEqual(meta1["visual"][0]["c"], "Slide 1")
            self.assertEqual(meta2["visual"][0]["c"], "Wikimedia Commons (CC0)")

    @unittest.skipUnless(os.getenv("STUDYSYNC_MEDIA_TEST")=="1","Optional local media test")
    def test_pdf_media(self):
        self.assertEqual(self.upload().status_code,200)
        self.check_media()

    @unittest.skipUnless(os.getenv("STUDYSYNC_OFFICE_TEST")=="1","Optional LibreOffice test")
    def test_pptx_media(self):
        response=self.upload(pptx(), "counting.pptx")
        self.assertEqual(response.status_code,200,response.text)
        self.check_media()
