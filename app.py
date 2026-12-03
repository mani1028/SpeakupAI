import asyncio
import logging
import os
from collections import OrderedDict
from functools import wraps
from threading import Lock
from time import monotonic

import edge_tts
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request
from werkzeug.middleware.proxy_fix import ProxyFix

from ai_engine import GrammarBot
from learning import (
    CATALOG, GOALS, LANGUAGES, LESSONS, LEVELS, TASKS, compare_answer, comparison,
    daily_phrase, daily_twister, lesson_tasks, option, public_task,
)

load_dotenv()
logger = logging.getLogger(__name__)
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 32 * 1024
SERVERLESS = any(os.environ.get(name) for name in ("VERCEL", "VERCEL_ENV", "AWS_LAMBDA_FUNCTION_NAME"))
if SERVERLESS:
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=1, x_proto=1)

ai = GrammarBot()
OFFLINE_MODE = os.environ.get("OFFLINE_MODE", "").lower() in ("1", "true", "yes")
VOICE = {
    "English": "en-US-AriaNeural",
    "Telugu": "te-IN-ShrutiNeural",
    "Hindi": "hi-IN-MadhurNeural",
    "Tamil": "ta-IN-PallaviNeural",
    "Spanish": "es-ES-ElviraNeural",
    "French": "fr-FR-DeniseNeural",
}
request_log = OrderedDict()
request_lock = Lock()


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify(error="This request is too large. Shorten your answer and try again."), 413


def payload():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


def rate_limit(limit):
    def decorate(view):
        @wraps(view)
        def limited(*args, **kwargs):
            now = monotonic()
            key = (view.__name__, request.remote_addr)
            with request_lock:
                while request_log:
                    oldest = next(iter(request_log))
                    if now - request_log[oldest][-1] < 60:
                        break
                    request_log.popitem(last=False)
                recent = [stamp for stamp in request_log.get(key, []) if now - stamp < 60]
                if len(recent) >= limit:
                    retry_after = max(1, int(60 - (now - recent[0])) + 1)
                    return jsonify(error="Please wait a moment and try again."), 429, {
                        "Retry-After": str(retry_after),
                    }
                request_log[key] = [*recent, now]
                request_log.move_to_end(key)
                if len(request_log) > 2048:
                    request_log.popitem(last=False)
            return view(*args, **kwargs)
        return limited
    return decorate


def settings(data):
    return (
        option(data.get("level"), LEVELS, "beginner"),
        option(data.get("native_lang"), LANGUAGES, "English"),
    )


def recent_history(value):
    if not isinstance(value, list):
        return []
    history = []
    for turn in value[-4:]:
        if not isinstance(turn, dict):
            continue
        role = option(turn.get("role"), ("user", "assistant", "model", "ai"), "user")
        parts = turn.get("parts")
        text = parts[0] if isinstance(parts, list) and parts else turn.get("content")
        if isinstance(text, str) and text.strip():
            history.append({"role": "user" if role == "user" else "assistant", "content": text[:500]})
    return history


def feedback_response(task, result, attempt_id):
    return jsonify({
        **result,
        "attempt_id": attempt_id,
        "skill": task["skill"],
        "conversational_reply": result["reason"],
        "improved_version": result["example"],
        "native_explanation": result.get("native_explanation", ""),
    })


@app.get("/")
def dashboard():
    lesson_cards = [
        {key: lesson[key] for key in ("mode", "title", "description", "group", "minutes")}
        for lesson in CATALOG
    ]
    return render_template(
        "dashboard.html", daily_word=daily_phrase(), daily_twister=daily_twister(), lessons=lesson_cards,
        languages=LANGUAGES, levels=LEVELS, goals=GOALS,
    )


@app.get("/practice/<mode>")
def practice(mode):
    lesson = LESSONS.get(mode)
    if lesson is None:
        return render_template("missing.html"), 404
    return render_template("speaking.html", lesson=lesson)


@app.get("/api/tongue-twister")
def tongue_twister():
    level = request.args.get("level")
    variant = request.args.get("variant", "0")
    if (level is not None and level not in LEVELS) or not (
        variant.isascii() and variant.isdecimal() and len(variant) <= 3
    ):
        return jsonify(error="Choose a valid tongue twister and try again."), 400
    return jsonify(daily_twister(level=level, variant=int(variant))), {"Cache-Control": "no-store"}


@app.get("/test")
def test_page():
    return render_template("test.html")


@app.post("/api/start")
def start_session():
    data = payload()
    mode = option(data.get("mode"), LESSONS, "conversation")
    level, language = settings(data)
    lesson = LESSONS[mode]
    tasks = lesson_tasks(lesson, level)
    review_id = data.get("review_task_id")
    if review_id is not None:
        entry = TASKS.get(review_id) if isinstance(review_id, str) else None
        if not entry or entry[0]["mode"] != mode:
            return jsonify(error="This review exercise is unavailable."), 404
        tasks = [entry[1]]
    public_tasks = [public_task(task, language) for task in tasks]
    first = public_tasks[0]
    reply = " ".join(filter(None, (first["prompt"], first.get("source"))))
    return jsonify(reply=reply, mode=mode, title=lesson["title"], level=level, tasks=public_tasks)


@app.post("/api/analyze")
@app.post("/api/analyze_text")
@rate_limit(30)
def analyze():
    data = payload()
    text = data.get("text", data.get("answer"))
    if not isinstance(text, str) or not text.strip():
        return jsonify(error="Enter an answer to continue."), 400
    text = text.strip()
    if len(text) > 2000:
        return jsonify(error="Keep your answer under 2,000 characters."), 400

    mode = option(data.get("mode"), LESSONS, "conversation")
    level, language = settings(data)
    lesson = LESSONS[mode]
    task_id = data.get("task_id")
    if task_id is None:
        task = lesson_tasks(lesson, level)[0]
    else:
        entry = TASKS.get(task_id) if isinstance(task_id, str) else None
        if entry is None or entry[0]["mode"] != mode:
            return jsonify(error="This exercise is unavailable."), 400
        task = entry[1]

    attempt_id = data.get("attempt_id")
    if attempt_id is not None and (not isinstance(attempt_id, str) or not 1 <= len(attempt_id) <= 80):
        return jsonify(error="Invalid attempt ID."), 400

    if task.get("twister") or data.get("self_check") is True:
        return feedback_response(task, comparison(task), attempt_id)
    result = compare_answer(task, text)
    if result is None and not OFFLINE_MODE and ai.is_available:
        result = ai.assess(text, public_task(task, language), mode, level, language, recent_history(data.get("history")))
    return feedback_response(task, result or comparison(task), attempt_id)


async def synthesize(text, voice, slow):
    communicate = edge_tts.Communicate(text, voice, rate="-25%" if slow else "+0%")
    audio = bytearray()
    async for chunk in communicate.stream():
        if chunk["type"] == "audio":
            audio.extend(chunk["data"])
    return bytes(audio)


@app.post("/api/speak")
@rate_limit(30)
def speak_text():
    data = payload()
    text = data.get("text")
    if not isinstance(text, str) or not text.strip() or len(text) > 2000:
        return jsonify(error="Enter text under 2,000 characters."), 400
    voice = VOICE[option(data.get("language"), LANGUAGES, "English")]
    try:
        audio = asyncio.run(asyncio.wait_for(synthesize(text.strip(), voice, data.get("slow") is True), 8))
    except Exception as error:
        logger.warning("Audio generation failed (%s)", type(error).__name__)
        audio = b""
    if not audio:
        return jsonify(error="Audio is unavailable. You can still read the text."), 503
    return Response(audio, mimetype="audio/mpeg", headers={"Cache-Control": "no-store"})


@app.get("/api/health")
def health():
    return jsonify(status="ok", ai_available=ai.is_available and not OFFLINE_MODE, serverless=SERVERLESS)


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes")
    app.run(debug=debug, host="0.0.0.0", port=int(os.environ.get("PORT", 7860)))
