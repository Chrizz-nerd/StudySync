# StudySync

StudySync turns a PowerPoint or PDF into a narrated video you can pause, question and come back to. Each slide gets its own chapter, so you can replay the one explanation you missed without sitting through the whole lecture again.

**[Watch the demo (MP4, 12 MB)](demo/StudySync-Demo-10x.mp4)** · [Run it locally](#run-studysync-on-your-computer) · [Developer guide](docs/StudySync.md)

[![StudySync playing a lesson on earthquake damage, with the tutor beside the video](demo/screenshots/lesson.png)](demo/StudySync-Demo-10x.mp4)

The demo follows a ten-slide presentation on earthquakes. It took about **5–6 minutes** to turn that deck into a video, so the recording speeds up the wait. Your time will depend on the slides, your computer and the AI provider.

## Studying with StudySync

Imagine you're halfway through a lesson on earthquake safety. The slide tells you what to do when the ground starts shaking, but now you're wondering what makes it shake in the first place.

Pause the video and open **Doubt Solver**. You can ask about the slide, follow up on the answer or explore a related topic that the slides leave out. The tutor uses your recent questions for context and redirects unrelated ones.

![A student asks what causes stress underground while watching a lesson on earthquakes](demo/screenshots/doubt-solver.png)

### Check what you remember

| Take Quiz | Save for later |
| --- | --- |
| ![First of five questions about earthquakes](demo/screenshots/quiz.png) | ![Downloaded slide notes, presentation and video](demo/screenshots/downloads.png) |
| Answer five questions about the current slide. Each answer comes with an explanation. Retakes shuffle the choices and favor unseen questions, so you may still see a repeat. | **Study Notes** gives you a PDF for one slide. **Study Resources** has the full study guide, a PDF of the slides and the narrated 720p MP4. |

### Make the lesson fit your pace

- Follow the transcript, jump between chapters or change playback speed from 0.5× to 2×.
- Switch between light and dark mode in **Settings**. Your browser remembers your theme and audio preferences.
- Collapse the sidebar or drag the tutor's left edge to make room for the video. Double-click the edge to reset it. On smaller screens the tutor sits below the player.
- If generation stops, you can resume from saved chapters. To return later, choose **Reopen my current presentation** in the same browser within 24 hours.

<details>
<summary>See the homepage, upload screen and conversion progress</summary>

| Homepage | About StudySync |
| --- | --- |
| ![StudySync homepage with the Start Now button](demo/screenshots/home.png) | ![Overview of the narrated lesson workflow](demo/screenshots/about.png) |
| **Choose a PowerPoint or PDF** | **Follow the conversion** |
| ![Workspace with a drop area for up to 20 slides](demo/screenshots/upload.png) | ![Progress for reading slides, writing notes and recording narration](demo/screenshots/progress.png) |

</details>

## Run StudySync on your computer

You'll need **Python 3.12**, **Node.js 20 or later (tested with 24)** with npm, and a **Gemini API key** for the default setup. Install **LibreOffice** if you plan to upload PowerPoint files. You can skip it for PDFs.

Open a terminal and clone the project. If you downloaded the ZIP, unzip it and open a terminal in the folder containing this README instead.

```bash
git clone https://github.com/Chrizz-nerd/StudySync.git
cd StudySync
```

### 1. Install the dependencies and voices

The first setup needs internet access to install packages and download the Piper and Kokoro voices. The npm commands use the versions in [package-lock.json](frontend/package-lock.json) and build the homepage. You only need to do this once unless you change the dependencies or frontend.

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
.\.venv\Scripts\python.exe backend\scripts\download_voices.py
if (!(Test-Path backend\.env)) { Copy-Item backend\.env.example backend\.env }
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
```

If Windows cannot find the `py` launcher, run `python --version`. If it reports Python 3.12, use `python -m venv .venv` for the first command.

**macOS or Linux**

```bash
python3.12 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python backend/scripts/download_voices.py
[ -f backend/.env ] || cp backend/.env.example backend/.env
npm --prefix frontend ci
npm --prefix frontend run build
```

### 2. Add your API key

Open `backend/.env` in a text editor. Find the `GEMINI_API_KEY` line, paste your key after the equals sign and save the file. You can get a key from [Google AI Studio](https://aistudio.google.com/apikey).

```dotenv
STUDYSYNC_AI_PROVIDER=gemini
GEMINI_API_KEY=your_key_here
STUDYSYNC_TTS_PROVIDER=piper
```

Keep your key in `backend/.env`, which Git ignores. Leave the [example file](backend/.env.example) free of credentials.

The default setup sends slide content and tutor questions to Gemini. It can also send image search terms to Wikimedia Commons. Set `STUDYSYNC_WEB_FIGURES=0` to disable those searches. Piper generates the narration on your computer. If you're working with private material, check what you're allowed to share before uploading it. The [setup guide](docs/StudySync.md) covers other providers, including local Ollama.

### 3. Start your first lesson

On **Windows**, double-click [Start-StudySync.cmd](Start-StudySync.cmd). On **macOS or Linux**, run this command from the project folder.

```bash
.venv/bin/python -m uvicorn server:app --app-dir backend --host 127.0.0.1 --port 8000 --no-proxy-headers
```

Open [StudySync on your computer](http://127.0.0.1:8000/), select **Start Now** and upload a `.pdf`, `.ppt` or `.pptx` file. Keep the terminal open while you study. For your first lesson, try a short PDF with a familiar diagram. Check the explanation against the original, especially formulas, labels and numbers. FastAPI serves the homepage and the study workspace together.

With the example settings, you can upload one file per day per IP address, up to 20 MB and 20 slides, and ask five chat questions per day per IP address. Save your video and notes before the 24-hour session expires.

## How a slide becomes a lesson

1. LibreOffice converts PowerPoint files to PDF. PDFium then renders each page so the AI can read both the text and the diagrams.
2. The AI writes a short explanation, board notes and quiz questions for each slide. If a slide lacks a useful diagram, StudySync can look for an openly licensed one on Wikimedia Commons.
3. Piper reads the explanation aloud. StudySync uses the audio timings to decide when each step appears on screen.
4. FFmpeg joins the chapters into one video. The player uses the same timings to keep the transcript and chapter controls in sync.

## Finding your way around the code

| If you want to change… | Start here |
| --- | --- |
| The React homepage | [frontend/src](frontend/src) |
| The video player, quizzes or chat interface | [backend/static](backend/static) |
| Uploads, sessions or downloads | [server.py](backend/server.py) |
| PowerPoint and PDF handling | [slide_exporter.py](backend/slide_exporter.py) |
| AI requests and lesson generation | [ai_provider.py](backend/services/ai_provider.py) and [narration.py](backend/narration.py) |
| Narration and video assembly | [lesson_processor.py](backend/lesson_processor.py) and [notes_video.py](backend/services/notes_video.py) |

The [setup scripts](backend/scripts) download voices and check AI connectivity.

## Running the tests

The [tests](backend/tests) use simulated AI replies, so they won't spend your API credits. Run them after completing the setup above.

**Windows (PowerShell)**

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
```

**macOS or Linux**

```bash
.venv/bin/python -m unittest discover -s backend/tests -v
```

To test real PDF rendering and PowerPoint conversion too, set `STUDYSYNC_MEDIA_TEST=1` and `STUDYSYNC_OFFICE_TEST=1` in your terminal before running the tests. The [developer guide](docs/StudySync.md) includes the exact commands, voice settings and deployment notes.

### Dependency audit exception

The Python audit flags Pillow’s [CVE-2026-137940](https://github.com/advisories/GHSA-rr9w-vmjp-9cg9). StudySync doesn’t use the affected ImageMath division or modulo operations. CI warns about this specific advisory while no fix is available and still blocks other findings. Revisit the exception before using ImageMath or when a patch is available.

## Acknowledgements

Thanks to [Bhadra-99](https://github.com/Bhadra-99) and [brinda11-ux](https://github.com/brinda11-ux) for contributing to StudySync. Bhadra-99 helped build the backend.
