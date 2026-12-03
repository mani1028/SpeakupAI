import unittest
from datetime import date, timedelta
from unittest.mock import AsyncMock, patch

import app
from ai_engine import validate_feedback
from learning import CATALOG, LANGUAGES, LEVELS, TASKS, daily_phrase, daily_twister, public_task


class LearningTests(unittest.TestCase):
    def setUp(self):
        app.request_log.clear()
        self.client = app.app.test_client()

    def test_lesson_pages_have_three_unique_tasks_per_level(self):
        self.assertEqual(self.client.get("/").status_code, 200)
        self.assertEqual(self.client.get("/test").status_code, 200)
        self.assertEqual(self.client.get("/practice/unknown").status_code, 404)
        self.assertEqual(len(TASKS), sum(len(lesson["tasks"]) for lesson in CATALOG))
        for lesson in CATALOG:
            mode = lesson["mode"]
            self.assertEqual(self.client.get("/practice/" + mode).status_code, 200)
            seen = set()
            for level in LEVELS:
                with self.subTest(mode=mode, level=level):
                    data = self.client.post("/api/start", json={"mode": mode, "level": level}).json
                    ids = {task["id"] for task in data["tasks"]}
                    self.assertEqual(len(ids), 3)
                    self.assertFalse(ids & seen)
                    seen.update(ids)

    def test_translation_opens_with_a_real_sentence(self):
        for language in LANGUAGES:
            with self.subTest(language=language):
                data = self.client.post("/api/start", json={
                    "mode": "reflex_drill", "native_lang": language,
                }).json
                first = data["tasks"][0]
                self.assertTrue(first["source"])
                self.assertIn(first["source"], data["reply"])
                self.assertEqual(first["source_language"], "Telugu" if language == "English" else language)

    def test_known_error_can_be_corrected_offline(self):
        with patch.object(app, "OFFLINE_MODE", True):
            wrong = self.client.post("/api/analyze", json={
                "text": "I goes to office yesterday.", "task_id": "yesterday", "attempt_id": "first",
            }).json
            right = self.client.post("/api/analyze", json={
                "text": "I went to the office yesterday.", "task_id": "yesterday", "attempt_id": "second",
            }).json
            self.assertEqual(wrong["outcome"], "retry")
            self.assertEqual(wrong["improved_version"], "Yesterday I went to the office.")
            self.assertEqual(wrong["attempt_id"], "first")
            self.assertEqual(right["outcome"], "correct")

    def test_tongue_twister_exposes_line_without_grading_pronunciation(self):
        lesson = self.client.post("/api/start", json={"mode": "tongue_twisters"}).json
        first = lesson["tasks"][0]
        self.assertTrue(first["twister"])
        self.assertEqual(first["prompt"], "Red lorry, yellow lorry.")
        data = self.client.post("/api/analyze", json={
            "mode": "tongue_twisters", "task_id": first["id"], "text": first["prompt"],
        }).json
        self.assertEqual(data["status"], "self_check")
        self.assertIsNone(data["score"])

    def test_today_shows_both_daily_activities_and_rotates_them(self):
        first = date(2026, 1, 1)
        next_day = first + timedelta(days=1)
        self.assertNotEqual(daily_phrase(first)["word"], daily_phrase(next_day)["word"])
        self.assertNotEqual(daily_twister(first)["id"], daily_twister(next_day)["id"])
        page = self.client.get("/").get_data(as_text=True)
        self.assertIn('id="daily-word-dialog"', page)
        self.assertIn('id="daily-twister-dialog"', page)
        self.assertIn(daily_phrase()["word"], page)
        self.assertIn(daily_twister()["prompt"], page)

    def test_dynamic_twisters_are_stable_for_the_day_and_vary_by_date(self):
        first = date(2026, 1, 1)
        self.assertEqual(daily_twister(first), daily_twister(first))
        lines = {daily_twister(first + timedelta(days=offset))["prompt"] for offset in range(90)}
        self.assertEqual(len(lines), 90)

    def test_requesting_another_twister_keeps_level_and_changes_prompt(self):
        for level in LEVELS:
            prompts = set()
            variant = 0
            for _ in range(8):
                response = self.client.get("/api/tongue-twister", query_string={"level": level, "variant": variant})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json["level"], level)
                self.assertTrue(response.json["hint"])
                prompts.add(response.json["prompt"])
                variant = response.json["next_variant"]
            self.assertEqual(len(prompts), 8)
        for query in ({"level": "expert"}, {"variant": "-1"}, {"variant": "bad"}, {"variant": "1000"}):
            self.assertEqual(self.client.get("/api/tongue-twister", query_string=query).status_code, 400)

    def test_open_ended_offline_answer_is_not_graded(self):
        with patch.object(app, "OFFLINE_MODE", True):
            data = self.client.post("/api/analyze_text", json={
                "mode": "email_drafter", "text": "Could you let me take a day off?",
            }).json
            self.assertEqual(data["status"], "self_check")
            self.assertIsNone(data["score"])
            self.assertIn("Friday", data["example"])

    def test_review_uses_a_different_task_for_the_same_skill(self):
        lesson, task = TASKS["yesterday"]
        target = public_task(task, "English")["review_target"]
        self.assertNotEqual(target["id"], "yesterday")
        review = self.client.post("/api/start", json={
            "mode": lesson["mode"], "review_task_id": target["id"],
        }).json
        self.assertEqual(len(review["tasks"]), 1)
        self.assertEqual(review["tasks"][0]["skill"], task["skill"])
        self.assertNotEqual(review["tasks"][0]["prompt"], task["prompt"])

    def test_invalid_payloads_are_rejected(self):
        for payload in ({"text": " "}, {"text": ["hi"]}, {"text": "a" * 2001},
                        {"text": "Hello", "task_id": []}, {"text": "Hello", "attempt_id": []}):
            with self.subTest(payload=payload):
                self.assertEqual(self.client.post("/api/analyze", json=payload).status_code, 400)
        self.assertEqual(self.client.post("/api/analyze", json={"text": "a" * 35000}).status_code, 413)
        self.assertEqual(self.client.post("/api/start", json={"review_task_id": []}).status_code, 404)

    def test_tutor_score_preserves_its_scale(self):
        feedback = validate_feedback({
            "outcome": "retry", "score": 8, "example": "This is a test.", "reason": "Use a verb.",
        })
        self.assertEqual(feedback["score"], 8)
        self.assertIsNone(validate_feedback({"outcome": "correct", "score": True}))
        with patch.object(app, "OFFLINE_MODE", False), patch.object(app.ai, "client", object()), patch.object(
            app.ai, "assess", return_value=feedback,
        ) as assess:
            data = self.client.post("/api/analyze", json={
                "mode": "reflex_drill", "native_lang": "Telugu", "task_id": "translate-home", "text": "Some answer",
            }).json
            self.assertEqual(data["score"], 8)
            self.assertEqual(assess.call_args.args[1]["source_language"], "Telugu")
            assess.return_value = None
            data = self.client.post("/api/analyze", json={"text": "An open answer"}).json
            self.assertEqual(data["status"], "self_check")

    def test_audio_response_and_provider_failure(self):
        with patch.object(app, "synthesize", new_callable=AsyncMock) as synthesize:
            synthesize.return_value = b"audio"
            response = self.client.post("/api/speak", json={"text": "Hello", "language": "Telugu", "slow": True})
            self.assertEqual(response.mimetype, "audio/mpeg")
            self.assertEqual(response.headers["Cache-Control"], "no-store")
            synthesize.assert_awaited_once_with("Hello", app.VOICE["Telugu"], True)
            synthesize.return_value = b""
            self.assertEqual(self.client.post("/api/speak", json={"text": "Hello"}).status_code, 503)


if __name__ == "__main__":
    unittest.main()
