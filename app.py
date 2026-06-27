from flask import Flask, render_template, request, jsonify, send_from_directory, send_file, Response, session
import os
import re
import json
import time
import asyncio
import hashlib
import edge_tts
from datetime import datetime
from dotenv import load_dotenv
from ai_engine import GrammarBot, VALID_MODES
from functools import wraps

load_dotenv()

app = Flask(__name__, static_folder="static")
app.secret_key = os.environ.get("FLASK_SECRET", "dev_fallback_supernova_secret")

ai = GrammarBot()

OFFLINE_MODE = os.environ.get("OFFLINE_MODE", "false").lower() in ("1", "true", "yes")
DAILY_WORD_FILE = "daily_word_cache.json"

# Ensure writable audio cache at startup (Docker-friendly)
AUDIO_CACHE_DIR = os.path.join(app.static_folder, "audio_cache")
os.makedirs(AUDIO_CACHE_DIR, exist_ok=True)


def get_json_data():
    data = request.get_json(silent=True)
    return data if isinstance(data, dict) else {}


@app.after_request
def after_request(response):
    response.headers.add("Access-Control-Allow-Origin", "*")
    response.headers.add("Access-Control-Allow-Headers", "Content-Type,Authorization")
    response.headers.add("Access-Control-Allow-Methods", "GET,PUT,POST,DELETE,OPTIONS")
    return response


request_log = {}


def rate_limiter(limit=20, window=60, key_prefix="rl_"):
    def decorator(f):
        @wraps(f)
        def decorated_function(*args, **kwargs):
            identifier = session.get("user_id", request.remote_addr)
            cache_key = f"{key_prefix}_{identifier}"
            current_time = time.time()

            if cache_key not in request_log:
                request_log[cache_key] = []

            request_log[cache_key] = [
                t for t in request_log[cache_key] if current_time - t < window
            ]

            if len(request_log[cache_key]) >= limit:
                return jsonify({
                    "error": "Rate limit exceeded",
                    "retry_after": window,
                    "limit": limit,
                    "window": window,
                    "conversational_reply": "You are speaking a bit too fast! Please wait a moment.",
                    "improved_version": "Rate limit exceeded.",
                    "score": 0,
                    "native_explanation": "System Cooldown Active",
                }), 429

            request_log[cache_key].append(current_time)
            return f(*args, **kwargs)

        return decorated_function

    return decorator


def get_daily_word_smart():
    today_str = datetime.now().strftime("%Y-%m-%d")

    if os.path.exists(DAILY_WORD_FILE):
        try:
            with open(DAILY_WORD_FILE, "r") as f:
                data = json.load(f)
                if data.get("date") == today_str:
                    return data
        except (json.JSONDecodeError, OSError):
            pass

    fallback = {
        "word": "Resilience",
        "meaning": "The capacity to recover quickly from difficulties.",
        "example": "She showed great resilience after the setback.",
        "date": today_str,
    }

    if not ai.is_available:
        return fallback

    try:
        prompt = (
            "Give one useful English vocabulary word for intermediate learners, "
            "its clear definition, and a natural example sentence. "
            'Return JSON: {"word": "...", "meaning": "...", "example": "..."}'
        )
        response = ai.client.chat.completions.create(
            messages=[{"role": "user", "content": prompt}],
            model=ai.model_id,
            response_format={"type": "json_object"},
        )
        new_word = json.loads(response.choices[0].message.content)
        new_word["date"] = today_str

        with open(DAILY_WORD_FILE, "w") as f:
            json.dump(new_word, f)

        return new_word
    except Exception as e:
        print(f"Daily Word Error: {e}")
        return fallback


def build_analyze_response(data):
    text = data.get("text", "")
    mode = data.get("mode", "conversation")
    native_lang = data.get("native_lang", "Hindi")
    history = data.get("history", [])

    if OFFLINE_MODE or not ai.is_available:
        import random

        responses = [
            "That's interesting. Tell me more.",
            "Good point! How would you say that differently?",
            "I understand. What happened next?",
            "Great! Let's continue practicing.",
        ]
        return jsonify({
            "conversational_reply": random.choice(responses),
            "improved_version": text or "No input received.",
            "score": 85 if text.strip() else 0,
            "native_explanation": "Practice mode active (Offline)",
        })

    ai_result = ai.analyze(text, history=history, mode=mode, native_lang=native_lang)

    raw_score = ai_result.get("score", "0")
    try:
        match = re.search(r"\d+", str(raw_score))
        num = int(match.group()) if match else 0
        if num <= 10:
            num *= 10
        score_val = min(100, num)
    except (TypeError, ValueError):
        score_val = 0

    corrections = ai_result.get("corrections", [])
    if isinstance(corrections, list):
        native_explanation = " • ".join(str(c) for c in corrections if c)
    else:
        native_explanation = str(corrections) if corrections else ""

    return jsonify({
        "conversational_reply": ai_result.get("reply"),
        "improved_version": ai_result.get("corrected"),
        "score": score_val,
        "native_explanation": native_explanation,
    })


@app.route("/")
def dashboard():
    word_data = get_daily_word_smart()
    return render_template("dashboard.html", daily_word=word_data)


@app.route("/practice/<mode>")
def practice(mode):
    if mode not in VALID_MODES:
        return render_template("speaking.html", mode="conversation"), 404
    return render_template("speaking.html", mode=mode)


@app.route("/test")
def test_page():
    return render_template("test.html")


@app.route("/api/start", methods=["POST"])
def start_session():
    data = get_json_data()
    mode = data.get("mode", "conversation")
    if mode not in VALID_MODES:
        mode = "conversation"
    native_lang = data.get("native_lang", "Hindi")
    reply = ai.generate_intro(mode, native_lang)
    return jsonify({"reply": reply})


@app.route("/api/analyze", methods=["POST"])
@app.route("/api/analyze_text", methods=["POST"])
@rate_limiter(limit=20, window=60)
def analyze():
    data = get_json_data()
    if not data.get("text", "").strip():
        return jsonify({
            "conversational_reply": "I didn't catch that. Please try speaking again.",
            "improved_version": "",
            "score": 0,
            "native_explanation": "No speech detected",
        }), 400
    return build_analyze_response(data)


@app.route("/api/speak", methods=["POST"])
@rate_limiter(limit=30, window=60, key_prefix="tts")
def speak_text():
    data = get_json_data()
    text = data.get("text", "").strip()
    if not text:
        return jsonify({"error": "No text provided"}), 400

    text_hash = hashlib.md5(text.encode("utf-8")).hexdigest()
    cache_path = os.path.join(AUDIO_CACHE_DIR, f"{text_hash}.mp3")

    if os.path.exists(cache_path):
        return send_file(cache_path, mimetype="audio/mpeg")

    is_short_phrase = len(text) < 100

    if is_short_phrase:
        async def generate_and_save():
            communicate = edge_tts.Communicate(text, "en-US-AriaNeural")
            await communicate.save(cache_path)

        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            loop.run_until_complete(generate_and_save())
            loop.close()
            return send_file(cache_path, mimetype="audio/mpeg")
        except Exception as e:
            print(f"Cache Gen Error: {e}")

    def generate_audio_stream():
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            communicate = edge_tts.Communicate(text, "en-US-AriaNeural")

            async def stream_chunks():
                async for chunk in communicate.stream():
                    if chunk["type"] == "audio":
                        yield chunk["data"]

            gen = stream_chunks()
            while True:
                try:
                    chunk = loop.run_until_complete(gen.__anext__())
                    yield chunk
                except StopAsyncIteration:
                    break
        finally:
            loop.close()

    return Response(generate_audio_stream(), mimetype="audio/mpeg")


@app.route("/static/<path:filename>")
def serve_static(filename):
    return send_from_directory(app.static_folder, filename)


if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "false").lower() in ("1", "true", "yes")
    app.run(debug=debug, host="0.0.0.0", port=int(os.environ.get("PORT", 7860)))
