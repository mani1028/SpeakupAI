# SpeakupAI

SpeakupAI is an English practice app for short, guided lessons. Read or hear a prompt, type or speak your answer, and get one practical correction. Try again, move on, or save the correction for review.

## Run locally

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
.venv/bin/python app.py
```

Open [http://localhost:7860](http://localhost:7860). Use Python 3.12 to match the project's runtime configuration. The app starts without an AI key. Catalog answers can be checked directly, and open-ended answers get a sample for self-check when the tutor is unavailable.

For open-ended feedback, add an optional `.env` file:

```dotenv
GROQ_API_KEY=your_key
# Optional
# GROQ_MODEL=llama-3.1-8b-instant
# OFFLINE_MODE=true
```

On Vercel, set the same environment variables in the project settings. Flask remains the deployment entry point. For Docker, build with `docker build -f dockerfile -t speakup-ai .` and map port 7860 when starting the container.

## Using the app

| Screen | What it does |
|---|---|
| Today | Recommends the next lesson and offers a daily word and tongue twister with examples and audio. |
| Practice | Offers Everyday English, Job Interview, Email Assist, Translation Drill, Topic Talk, Listening Practice, and Tongue Twisters. |
| Progress | Shows completed lessons, practice days, saved corrections and review dates. |
| Settings | Sets your goal, level, explanation language, and audio speed. |

Microphone input depends on browser speech support and permission. Review and edit the transcript before submitting. Audio uses an available browser voice or the Edge TTS integration. Translations show their source text. Listening exercises offer a transcript for assisted practice. The optional Topic Talk timer leaves the answer available after one minute.

Tongue Twisters focus on clear sounds. Listen slowly or at normal speed and repeat each line aloud three times. Repetitions are self-reported and count as practice.
On Today, the daily twister and the **Another twister** button generate lines from the sound-focused patterns in [content/twister_patterns.json](content/twister_patterns.json).

Guest settings and progress stay in the current browser. The app sends your answer and a short portion of the current lesson context to Groq when it needs open-ended feedback. The server does not keep an answer history. Only corrections you save appear in Progress. Browser speech recognition may use a service provided by the browser.

## Content and API

Add exercise content in [content/lessons.json](content/lessons.json) using stable task IDs and skill tags. Each mode has three exercises per level. Review links use the same skill in a fresh prompt when one is available.

| Endpoint | Purpose |
|---|---|
| `POST /api/start` | Get a lesson's prompts by `mode`, `level`, and `native_lang`, or load one `review_task_id`. |
| `POST /api/analyze` | Submit `text`, `mode`, `task_id`, `level`, `native_lang`, and optionally `attempt_id` and recent `history`. Returns assessed or self-check feedback. |
| `POST /api/analyze_text` | Compatibility route for the analyze endpoint. |
| `POST /api/speak` | Generate audio from `text` with optional `language` and `slow` settings. |
| `GET /api/health` | Report app status and whether the AI client is configured. |

Run the API and catalog regression checks with `.venv/bin/python -m unittest discover -s tests`.
