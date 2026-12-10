import json

from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.test import APITestCase

from apps.assistant.models import ChatMessage, ChatSession
from apps.assistant.providers import StubProvider, build_system_prompt


class AssistantTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.user = User.objects.create_user("ali", password="Str0ng-Pass-123")
        self.client.force_authenticate(self.user)

    def send(self, message, **extra):
        return self.client.post("/api/assistant/messages/", {"message": message, **extra}, format="json")

    def test_json_reply(self):
        response = self.send("ls nima qiladi?")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["message"]["role"], "assistant")
        self.assertEqual(data["message"]["content"], StubProvider.REPLY)
        session = ChatSession.objects.get(id=data["session_id"])
        self.assertEqual(session.title, "ls nima qiladi?")
        self.assertEqual(session.messages.count(), 2)

    def test_continue_session(self):
        session_id = self.send("salom").json()["session_id"]
        self.send("yana", session_id=session_id)
        messages = self.client.get(f"/api/assistant/sessions/{session_id}/messages/").json()["messages"]
        self.assertEqual([m["role"] for m in messages], ["user", "assistant", "user", "assistant"])
        self.assertEqual(len(self.client.get("/api/assistant/sessions/").json()["sessions"]), 1)

    def test_streaming(self):
        response = self.send("salom", stream=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "text/event-stream")
        body = b"".join(response.streaming_content).decode()
        events = [block.split("\n") for block in body.strip().split("\n\n")]
        names = [e[0].removeprefix("event: ") for e in events]
        self.assertEqual(names[0], "start")
        self.assertEqual(names[-1], "done")
        text = "".join(json.loads(e[1].removeprefix("data: "))["text"] for e in events if e[0] == "event: delta")
        self.assertEqual(text, StubProvider.REPLY)
        self.assertEqual(ChatMessage.objects.filter(role="assistant").get().content, StubProvider.REPLY)

    def test_daily_limit(self):
        self.user.profile.ai_daily_limit = 2
        self.user.profile.save()
        self.assertEqual(self.send("1").status_code, 200)
        self.assertEqual(self.send("2").status_code, 200)
        self.assertEqual(self.send("3").status_code, 429)

    def test_other_users_session(self):
        session_id = self.send("salom").json()["session_id"]
        bob = User.objects.create_user("bob", password="Str0ng-Pass-123")
        self.client.force_authenticate(bob)
        self.assertEqual(self.send("x", session_id=session_id).status_code, 404)
        self.assertEqual(self.client.get(f"/api/assistant/sessions/{session_id}/messages/").status_code, 404)

    def test_delete_session(self):
        session_id = self.send("salom").json()["session_id"]
        self.assertEqual(self.client.delete(f"/api/assistant/sessions/{session_id}/messages/").status_code, 204)
        self.assertFalse(ChatSession.objects.exists())

    def test_system_prompt_lists_commands_only(self):
        prompt = build_system_prompt()
        self.assertIn("- grep:", prompt)
        self.assertIn("buyruq bajara olmaysan", prompt)
