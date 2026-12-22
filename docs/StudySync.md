# StudySync user guide

If you've already set up StudySync, [start a lesson](#start-a-lesson). If a video stopped halfway through, [try resuming it](#pick-up-where-you-left-off) before uploading the file again. A new upload starts a separate lesson.

## Set up StudySync for the first time

You'll need Python 3.12 and Node.js 20 or later (tested with 24) with npm. Install LibreOffice if you want to open PowerPoint presentations. You can start with a PDF and install LibreOffice later.

Open a terminal in the project folder, where you'll find `README.md` and `Start-StudySync.cmd`. Run the commands for your operating system. They create a Python environment, install the packages, download the voices and build the homepage. If you already have a settings file, these commands leave it alone. Run the commands from the project root. The frontend uses [package-lock.json](../frontend/package-lock.json) for repeatable installs.

**Windows · PowerShell**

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

### Connect Gemini

The [example settings](../backend/.env.example) use Gemini to explain slides and answer questions. Piper reads the explanations aloud on your computer.

1. Get a key from [Google AI Studio](https://aistudio.google.com/apikey).
2. Open `backend/.env`. Find `GEMINI_API_KEY=` and paste your key after the equals sign.
3. Leave `STUDYSYNC_AI_PROVIDER=gemini` and `STUDYSYNC_TTS_PROVIDER=piper` in place. Save the file.

Keep the key out of screenshots, commits and the example file. If you accidentally share it, revoke it and create a new one.

**Optional connection check** — Double-click [Check-StudySync.cmd](../Check-StudySync.cmd) on Windows. On macOS or Linux, run `.venv/bin/python backend/scripts/check_ai.py`. The check uses your selected AI provider. It sends a sample slide about counting circles and can use some of your AI quota.

## Start a lesson

On **Windows**, double-click [Start-StudySync.cmd](../Start-StudySync.cmd). On **macOS or Linux**, run this command from the project folder.

```bash
.venv/bin/python -m uvicorn server:app --app-dir backend --host 127.0.0.1 --port 8000 --no-proxy-headers
```

1. Keep the terminal open. Visit [StudySync](http://127.0.0.1:8000/) and select **Start Now**.
2. Choose a PDF, PPT or PPTX file. For a first run, try a few slides on a topic you already know. With the example settings, the limit is 20 MB and 20 slides.
3. Open **Progress** to see which part of the lesson StudySync is preparing. The player opens once the video is ready.
4. Pick a chapter and follow along in **Study Notes**. Pause on a tricky step and ask **Doubt Solver** a specific question, such as “Why did we divide by two here?” Take Quiz gives you five questions with shuffled choices. New lessons request six questions per slide. Retakes prioritize questions missing from the previous round. Older lessons can use matching questions based on saved teaching steps.

Check formulas, numbers and diagram labels against the original slides. The AI can get them wrong.

To stop the server, press **Ctrl+C** in the terminal. Start it again after changing `backend/.env`.

### Watch and save your work

- **Move around the lesson.** Use the chapter buttons, steps or timeline to revisit a point. You can slow playback to 0.5× or speed it up to 2×. Opening **Progress** pauses the video. **Open lesson** takes you back to the same spot.
- **Adjust the workspace.** Open **Settings** to switch themes, adjust volume, mute the narration or find help. Your browser remembers these choices when local storage is available.
- **Adjust the workspace.** On desktop, use the button above Workspace to switch between labels and icons. Drag the left edge of Doubt Solver or focus the handle and use the arrow keys. Double-click the handle to reset the width. The browser remembers both choices. On narrow screens the tutor sits below the lesson.
- **Ask about the presentation.** The tutor can explain the broader subject, including related concepts, tools and laws missing from the slides. It uses slide titles, the active slide and recent messages for context and redirects unrelated questions. If a follow-up is unclear, mention the slide or topic you mean.
- **Save a copy.** Select **Download MP4** or open **Study Resources** and choose **Full lesson video**. Choose **Study_Guide.pdf** for the full deck, or **Study Notes** then **Download PDF** for the current slide. The downloaded video plays at normal speed even if you watched at 2×. Replaying or downloading it doesn't generate new narration.

## Pick up where you left off

Use the same browser and profile you used for the upload. Select **Reopen my current presentation** to return to the player or check on a lesson that's still processing.

| What you see | What to do |
| --- | --- |
| **Resume from slide N** | Continue from the slide that needs work. StudySync checks the saved slides, scripts, audio and video clips, then reuses what it can. |
| **Rebuild from saved chapters** | Try this when the chapters are available but the final video needs to be put back together. |
| An error covering the workspace | Close it with **×**. The recovery button stays available if the lesson can resume. |
| The homepage after a hard refresh | Reopen the presentation in the same browser. A normal refresh reloads the workspace. |
| The original file or exported slides are missing | Upload the presentation again. This starts a new lesson. |

Generating missing explanations can use more AI requests. Changing voices may also mean recording the narration again. Save anything you want to keep before the 24-hour session ends.

### Common problems

| Problem | What to try |
| --- | --- |
| A PDF works but a PowerPoint file fails | Check that LibreOffice is installed. For a custom installation, set `SOFFICE_PATH` in `backend/.env` to the full path of `soffice` or `soffice.com` on Windows. Restart StudySync. If you're in a hurry, export the slides as a PDF. |
| Another lesson is processing (409) | Wait for it to finish. The server renders one presentation at a time. |
| StudySync can't find a voice | Run the `backend/scripts/download_voices.py` command from the setup section again. Check that the selected voice is installed. |
| The launcher says the homepage is missing | Run the two npm commands from setup in the project folder. |
| The provider is busy or a limit was reached | Check the retry time in the message. Your provider's quota and StudySync's daily limits are separate. |

LibreOffice uses a temporary profile for each conversion. If it crashes or times out, StudySync tries once more with a fresh profile.

## What gets shared and saved

With the default Gemini setup, StudySync sends slide images and extracted text to Gemini. If a slide needs a diagram, the app may send search terms to Wikimedia Commons. Turn this off with `STUDYSYNC_WEB_FIGURES=0`. For a tutor question, it can include the current slide, available slide titles, notes, your question and up to ten recent messages. Use material you're allowed to share with your provider.

A browser cookie gives you access to the current presentation for up to 24 hours. Later uploads trigger cleanup of expired lessons, so files can remain on disk after access expires. Keep the data folder private. By default, it's `backend/.data`, where SQLite also stores the usage counters.

| Limit with `STUDYSYNC_PERSONAL_MODE=0` | Allowance |
| --- | --- |
| Each presentation | 20 MB and 20 slides |
| Each IP address per day | 1 upload and 5 chat messages |
| Whole server per day | 30 AI request attempts tracked by the app |
| Daily reset | 00:00 UTC, or 5:30 AM in India |

If rendering fails, you get the upload slot back. AI calls already made still count. An identical question with the same context can reuse a saved answer. It still counts as a chat message.

For private use on your own computer, `STUDYSYNC_PERSONAL_MODE=1` removes the app's size, slide, message length and daily limits. Your provider's limits still apply. Keep personal mode **off** on a shared server.

## Change how lessons are made

Edit `backend/.env` and restart the server. You can leave these settings alone for your first lesson.

### Choose a provider

| Set `STUDYSYNC_AI_PROVIDER` to | How it works |
| --- | --- |
| `gemini` | Reads the slides, writes the lesson and answers questions. The example uses `GEMINI_MODEL=gemini-3.5-flash-lite`. |
| `openrouter` | Add an [OpenRouter key](https://openrouter.ai/settings/keys) as `OPENROUTER_API_KEY`. The example uses `google/gemma-4-31b-it:free` and requests zero-priced providers. |
| `ollama` | Runs slide reading, lesson generation and chat locally. Start Ollama and make sure the model named in `OLLAMA_VISION_MODEL` is installed. |
| `nvidia` | Uses local Ollama to read slides and answer questions. NVIDIA Nemotron writes the lesson. Set `NVIDIA_API_KEY` and configure Ollama. |

In personal mode, if OpenRouter is busy before an answer starts, StudySync can try `openrouter/free` once. Another free model may receive the material. If the provider asks for a wait longer than ten seconds, StudySync shows the retry time instead.

### Adjust speed and narration

Gemini processes the first slide on its own, then groups later slides in pairs. If a group fails, StudySync can try individual slides. If a reply is incomplete, it retries that slide once with a shorter prompt.

| Setting | Example value | What it controls |
| --- | --- | --- |
| `STUDYSYNC_GEMINI_BATCH_SIZE` | `2` | Slides per request after the first. Use `1` to handle each separately. |
| `STUDYSYNC_GEMINI_RPM` | `13` | How quickly the app sends Gemini requests. Adjust this to your quota. Setting it to `0` turns off local pacing. |
| `STUDYSYNC_RENDER_CONCURRENCY` | `4` | How many lesson preparation tasks can run at once. |
| `STUDYSYNC_TTS_PROVIDER` | `piper` | Use Piper or Kokoro for local speech, or `gemini` for cloud narration. |
| `PIPER_VOICE` | `en_US-lessac-medium` | The installed Piper voice to use. |
| `STUDYSYNC_TTS_CONCURRENCY` | `3` | How many chapters can be narrated at once. |
| `STUDYSYNC_VIDEO_CONCURRENCY` | `2` | How many chapter videos can be encoded at once. |

If the computer struggles during rendering, try lowering the narration and video settings to `1`. StudySync starts encoding each chapter as soon as its audio is ready. FFmpeg joins the H.264 clips into one MP4. The player uses the recorded audio timings to keep the transcript and chapter buttons in sync.

### Where the diagrams come from

StudySync first looks for diagrams and charts in the slides. It tries to skip repeated borders and decorations, then labels each figure with its slide number.

When a slide has no suitable figure, StudySync can search Wikimedia Commons for an openly licensed diagram and show the credit on screen. It skips pages such as covers and agendas. Set `STUDYSYNC_WEB_FIGURES=0` to turn off these searches, including when using Ollama.

## Working on the project

FastAPI serves the React homepage and the study workspace on the same port. You can rebuild them separately. Run these commands from the project folder. On macOS or Linux, use `npm` in place of `npm.cmd`.

| What you changed | What to run |
| --- | --- |
| [Homepage](../frontend/src/App.tsx), React components or images in `frontend/public` | `npm.cmd --prefix frontend run build` updates `frontend/dist`. |
| [Theme](../frontend/workspace-theme.css), utility classes or icons | `npm.cmd --prefix frontend run build:workspace` updates `workspace-utilities.css` and `workspace-icons.svg`. |
| [Workspace controls](../backend/static/app.js) or [component styles](../backend/static/styles.css) | Refresh the browser after saving. Rebuild the workspace too if you added utility classes or icons. |

### Run the tests

The automated tests simulate AI replies. They don't use provider credits. Run them after the initial setup. In a fresh terminal, run just the last line for the regular suite. Run all three lines to include the PDF and PowerPoint tests.

**Windows · PowerShell**

```powershell
$env:STUDYSYNC_MEDIA_TEST='1'
$env:STUDYSYNC_OFFICE_TEST='1'
.\.venv\Scripts\python.exe -m unittest discover -s backend/tests -v
```

**macOS or Linux**

```bash
export STUDYSYNC_MEDIA_TEST=1
export STUDYSYNC_OFFICE_TEST=1
.venv/bin/python -m unittest discover -s backend/tests -v
```

The optional tests render actual documents, generate narration and assemble video. The PowerPoint test needs LibreOffice. The flags stay set in that terminal until you unset them or close it.

### Before sharing a hosted instance

The local launcher listens on `127.0.0.1`. For hosting, build the homepage, install LibreOffice, download the voices and provide a private, persistent folder for lessons and usage counters. Use `STUDYSYNC_DATA_DIR` to choose that folder.

Keep keys in the host's secret settings and set `STUDYSYNC_PERSONAL_MODE=0`. Serve the app over HTTPS. Limit upload sizes at the reverse proxy and trust forwarded headers only from your own proxy. Test a PDF and a PowerPoint presentation on the host before sharing the link.
