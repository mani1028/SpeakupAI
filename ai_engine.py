import os
import json
import time
import hashlib
import re
from dotenv import load_dotenv
from groq import Groq

load_dotenv()

VALID_MODES = frozenset({
    "conversation",
    "email_drafter",
    "job_interview",
    "reflex_drill",
    "topic_talk",
})

# Block explicit off-topic homework/coding requests, not normal English vocabulary
OFF_TOPIC_PATTERNS = [
    re.compile(r"\b(write|generate|create|give)\s+(me\s+)?(some\s+)?(python|java|javascript|c\+\+|html|css)\s+(code|script|program)\b", re.I),
    re.compile(r"\b(solve|calculate)\s+(this|the|my)\s+(math|equation|problem|homework)\b", re.I),
    re.compile(r"\bwho\s+is\s+the\s+(current\s+)?president\b", re.I),
]


class GrammarBot:
    def __init__(self):
        self.api_key = os.environ.get("GROQ_API_KEY")
        self.client = None
        self.model_id = "llama-3.1-8b-instant"
        self.request_cache = {}
        self.cache_timeout = 300

        if not self.api_key:
            print("⚠️ WARNING: GROQ_API_KEY not found. AI features will use fallback responses.")
        else:
            self.client = Groq(api_key=self.api_key)
            print(f"✅ AI Connected to Groq ({self.model_id})")

    @property
    def is_available(self):
        return self.client is not None

    def generate_intro(self, mode, native_lang="Hindi"):
        """Generates the initial message when a user starts a practice mode."""
        if mode == "reflex_drill":
            return (
                f"Welcome to Reflex Drill! I'll give you a sentence in {native_lang}, "
                "and you translate it into English. Tap the mic when you're ready for the first one."
            )
        if mode == "job_interview":
            return (
                "Hello, I'm your interviewer today. Let's begin. "
                "Please tell me about yourself and why you're interested in this role."
            )
        if mode == "topic_talk":
            return (
                "Welcome to Topic Talk. Pick a topic — for example, your hometown, a hobby, or your career goals — "
                "and speak for about one minute. When you're ready, start speaking."
            )
        if mode == "email_drafter":
            return (
                "I'm your email assistant. Tell me who you're writing to and the main message. "
                "For example: 'Email my manager that I need Friday off for a family event.'"
            )
        return (
            "Hi! I'm SpeakUp, your English conversation partner. "
            "Let's chat naturally — I'll gently correct grammar and help you sound more fluent. "
            "How was your day?"
        )

    def analyze(self, text, history=None, mode="conversation", native_lang="Hindi"):
        if history is None:
            history = []

        if not text or not text.strip():
            return {
                "corrected": "I didn't hear anything.",
                "reply": "I didn't catch that. Tap the mic and try again.",
                "score": "0",
                "corrections": [],
            }

        if not self.is_available:
            return {
                "corrected": text,
                "reply": "AI service is unavailable. Add GROQ_API_KEY to your .env file and restart the app.",
                "score": "0",
                "corrections": ["AI offline"],
            }

        history_str = str([
            h.get("parts", [""])[0] if isinstance(h.get("parts"), list) else h.get("content", "")
            for h in history[-2:]
        ])
        cache_key = (
            f"{mode}_{hashlib.md5(text.encode()).hexdigest()}_"
            f"{hashlib.md5(history_str.encode()).hexdigest()}"
        )

        current_time = time.time()
        cached = self.request_cache.get(cache_key)
        if cached:
            cached_data, timestamp = cached
            if current_time - timestamp < self.cache_timeout:
                return cached_data
            del self.request_cache[cache_key]

        text_lower = text.lower().strip().strip("!.")

        greetings = ["hi", "hello", "hey", "good morning", "good evening", "good afternoon", "namaste", "hola"]
        closings = ["bye", "goodbye", "see you", "exit", "quit"]

        if text_lower in greetings:
            if mode == "reflex_drill":
                reply = f"Ready when you are! Translate your first {native_lang} sentence into English."
            elif mode == "job_interview":
                reply = "Good to meet you. When you're ready, tell me about yourself."
            elif mode == "topic_talk":
                reply = "Great! Choose a topic and start your one-minute speech whenever you're ready."
            elif mode == "email_drafter":
                reply = "Hello! Tell me who the email is for and what you'd like to say."
            else:
                reply = (
                    "Hello! I'm here to help you practice English conversation. "
                    "Speak naturally and I'll give you gentle corrections."
                )
            return {
                "corrected": text,
                "reply": reply,
                "score": "100",
                "corrections": [],
            }

        if text_lower in closings:
            return {
                "corrected": text,
                "reply": "Goodbye! Great practice session — keep it up.",
                "score": "100",
                "corrections": [],
            }

        if mode != "topic_talk" and any(pattern.search(text_lower) for pattern in OFF_TOPIC_PATTERNS):
            return {
                "corrected": text,
                "reply": "I'm here to help with English speaking and writing. Let's continue practicing English!",
                "score": "0",
                "corrections": ["Stay focused on English practice"],
            }

        guardrail = (
            "You are SpeakUp, an English tutor. Your ONLY job is to help users improve English "
            "grammar, vocabulary, fluency, and professional communication. "
            "Politely decline math, coding, or general-knowledge homework. "
            "Always respond in English. "
            f"The user's native language is {native_lang}; you may briefly explain a correction in {native_lang} "
            "inside the corrections array when it helps, but keep reply and corrected fields in English."
        )

        if mode == "email_drafter":
            system_msg = (
                f"{guardrail} "
                "Role: Professional email coach. Turn spoken notes into a polished business email. "
                "Score based on clarity, tone, and grammar of the user's spoken input. "
                'JSON keys: corrected (full email draft), reply (brief coaching note), score (0-100), corrections (list of tips).'
            )
        elif mode == "job_interview":
            system_msg = (
                f"{guardrail} "
                "Role: HR interviewer. 1) Give a corrected version of the candidate's answer. "
                "2) Brief feedback on grammar and professionalism. 3) Ask ONE new interview question. "
                'JSON keys: corrected, reply (feedback + next question), score (0-100), corrections.'
            )
        elif mode == "reflex_drill":
            system_msg = (
                f"{guardrail} "
                f"Role: Translation drill coach. 1) Evaluate the user's English translation. "
                f"2) Give the best natural English version in corrected. "
                f"3) In reply, say if it was correct and give the NEXT sentence in {native_lang} to translate. "
                'JSON keys: corrected, reply, score (0-100), corrections.'
            )
        elif mode == "topic_talk":
            system_msg = (
                f"{guardrail} "
                "Role: Speech coach. Evaluate fluency, vocabulary, and grammar. "
                "Do NOT penalize the topic — focus on English quality. "
                "Give a polished version in corrected and a thoughtful follow-up question in reply. "
                'JSON keys: corrected, reply, score (0-100), corrections (vocabulary/grammar tips).'
            )
        else:
            system_msg = (
                f"{guardrail} "
                "Role: Friendly conversation partner. Chat naturally, then gently correct mistakes. "
                "Keep replies short and encouraging. "
                'JSON keys: corrected (improved sentence), reply (natural response), score (0-100), corrections.'
            )

        messages = [{"role": "system", "content": system_msg}]

        if mode != "email_drafter":
            for turn in history[-4:]:
                role = "assistant" if turn.get("role") in ["model", "ai"] else "user"
                content = (
                    turn.get("parts", [""])[0]
                    if isinstance(turn.get("parts"), list)
                    else turn.get("content", "")
                )
                if content:
                    messages.append({"role": role, "content": content})

        messages.append({"role": "user", "content": text})

        for attempt in range(2):
            try:
                chat_completion = self.client.chat.completions.create(
                    messages=messages,
                    model=self.model_id,
                    temperature=0.7,
                    response_format={"type": "json_object"},
                )
                result = json.loads(chat_completion.choices[0].message.content)
                result.setdefault("reply", "Let's keep practicing!")
                result.setdefault("corrected", text)
                result.setdefault("score", "0")
                result.setdefault("corrections", [])
                self.request_cache[cache_key] = (result, time.time())
                return result
            except json.JSONDecodeError:
                print(f"⚠️ JSON Error on attempt {attempt + 1}. Retrying...")
            except Exception as e:
                print(f"❌ Groq API Error: {e}")
                break

        return {
            "corrected": text,
            "reply": "I'm having trouble processing that. Could you say it again?",
            "score": "0",
            "corrections": [],
        }
