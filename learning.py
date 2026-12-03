import json
import re
from datetime import date
from itertools import product
from pathlib import Path
from random import Random

LEVELS = ("beginner", "intermediate", "advanced")
LANGUAGES = ("English", "Telugu", "Hindi", "Tamil", "Spanish", "French")
GOALS = ("Everyday English", "Work & interviews", "Writing", "Pronunciation")
CATALOG = json.loads((Path(__file__).parent / "content" / "lessons.json").read_text(encoding="utf-8"))
LESSONS = {lesson["mode"]: lesson for lesson in CATALOG}
TASKS = {task["id"]: (lesson, task) for lesson in CATALOG for task in lesson["tasks"]}

WORDS = (
    ("clarify", "Make something easier to understand.", "Could you clarify what you mean?"),
    ("available", "Free to do something or ready to be used.", "I’m available after lunch."),
    ("suggest", "Offer an idea for someone to consider.", "I suggest we meet at four."),
    ("reliable", "Someone or something you can depend on.", "We need a reliable internet connection."),
    ("confirm", "Say that something is definite.", "Could you confirm the meeting time?"),
    ("prefer", "Like or want one thing more than another.", "I prefer to take the train."),
    ("prepare", "Get ready for something.", "I need to prepare for my interview."),
    ("adjust", "Change something slightly so it works better.", "We can adjust the schedule if you need more time."),
    ("brief", "Short and focused on the main points.", "Please give me a brief update after the call."),
    ("specific", "Clear and exact about what you mean.", "Can you give me a specific example?"),
    ("review", "Look at something again to check or improve it.", "I’ll review the draft before I send it."),
    ("mention", "Speak or write about something briefly.", "Please mention the new deadline in your email."),
    ("approach", "A way to deal with a task or problem.", "Let’s try a different approach."),
    ("improve", "Make something better or become better at it.", "Reading aloud helps me improve my speaking."),
)

TWISTER_PATTERNS = json.loads((Path(__file__).parent / "content" / "twister_patterns.json").read_text(encoding="utf-8"))
TWISTER_LINES = {}
for level, patterns in TWISTER_PATTERNS.items():
    lines = [
        (pattern["format"].format(*words), pattern["hint"])
        for pattern in patterns
        for words in product(*pattern["words"])
    ]
    Random(f"speakup-twisters-{level}").shuffle(lines)
    TWISTER_LINES[level] = lines


def daily_phrase(day=None):
    today = day or date.today()
    word, meaning, example = WORDS[today.toordinal() % len(WORDS)]
    return {"word": word, "meaning": meaning, "example": example}


def daily_twister(day=None, level=None, variant=0):
    today = day or date.today()
    date_index, daily_level = divmod(today.toordinal(), len(LEVELS))
    level = level or LEVELS[daily_level]
    lines = TWISTER_LINES[level]
    index = (date_index + variant) % len(lines)
    prompt, hint = lines[index]
    return {
        "id": f"{level}-{index}",
        "level": level,
        "prompt": prompt,
        "hint": hint,
        "next_variant": (variant + 1) % len(lines),
    }


def option(value, choices, default):
    return value if isinstance(value, str) and value in choices else default


def lesson_tasks(lesson, level):
    return [task for task in lesson["tasks"] if task["level"] in (level, "all")][:3]


def public_task(task, language):
    result = {key: task[key] for key in ("id", "prompt", "hint", "skill")}
    result["sample"] = {"example": task["example"], "reason": task["reason"]}
    lesson = TASKS[task["id"]][0]
    alternatives = [
        (other_lesson, other) for other_lesson, other in TASKS.values()
        if other["id"] != task["id"] and other["skill"] == task["skill"]
    ]
    if alternatives:
        alternatives.sort(key=lambda pair: (
            pair[1]["level"] not in (task["level"], "all"), pair[0] != lesson,
        ))
        other_lesson, other = alternatives[0]
        result["review_target"] = {"mode": other_lesson["mode"], "id": other["id"]}
    if "sources" in task:
        source_language = language if language in task["sources"] else "Telugu"
        result.update(source=task["sources"][source_language], source_language=source_language)
    if "audio" in task:
        result["audio"] = task["audio"]
    if task.get("twister"):
        result["twister"] = True
    return result


def normalize(text):
    return " ".join(re.findall(r"[a-z0-9']+", text.lower().replace("’", "'")))


def compare_answer(task, text):
    answer = normalize(text)
    accepted = [task["example"], *task.get("accepted", [])]
    if answer and any(normalize(candidate) == answer for candidate in accepted):
        return {
            "status": "assessed", "outcome": "correct", "example": text,
            "reason": "That works.", "score": 100,
        }
    if any(normalize(candidate) == answer for candidate in task.get("mistakes", [])):
        return {
            "status": "assessed", "outcome": "retry", "example": task["example"],
            "reason": task["reason"], "score": 0,
        }
    return None


def comparison(task):
    return {
        "status": "self_check", "outcome": "compare", "example": task["example"],
        "reason": task["reason"], "score": None,
    }
