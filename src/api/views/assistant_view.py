"""AI yordamchi chat API.

Hozir provayder vaqtinchalik (stub). Javob ikki xil ko'rinishda qaytadi:
  * "stream": true  → Server-Sent Events (text/event-stream): start, delta, done hodisalari;
  * aks holda       → oddiy JSON.
"""

import json

from django.http import StreamingHttpResponse
from django.shortcuts import get_object_or_404
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.renderers import BaseRenderer, JSONRenderer
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.assistant.models import ChatMessage, ChatSession
from apps.assistant.providers import build_system_prompt, get_provider
from apps.task.models import Profile

HISTORY_FOR_PROVIDER = 20


class EventStreamRenderer(BaseRenderer):
    media_type = "text/event-stream"
    format = "sse"

    def render(self, data, accepted_media_type=None, renderer_context=None):
        return data


class MessageInputSerializer(serializers.Serializer):
    session_id = serializers.IntegerField(required=False, allow_null=True)
    message = serializers.CharField(max_length=4000)
    stream = serializers.BooleanField(default=False)


def message_payload(message):
    return {"id": message.id, "role": message.role, "content": message.content, "created_at": message.created_at}


def _sse(event, data):
    return f"event: {event}\ndata: {json.dumps(data, ensure_ascii=False, default=str)}\n\n"


class AssistantMessageView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "assistant"
    renderer_classes = [JSONRenderer, EventStreamRenderer]

    @extend_schema(
        summary="AI yordamchiga xabar yuborish",
        request=MessageInputSerializer,
        responses={200: inline_serializer("AssistantReply", {
            "session_id": serializers.IntegerField(),
            "message": serializers.DictField(),
        })},
        tags=["assistant"],
    )
    def post(self, request):
        serializer = MessageInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        user = request.user

        profile, _ = Profile.objects.get_or_create(user=user)
        today = timezone.localdate()
        used = ChatMessage.objects.filter(
            session__user=user, role="user", created_at__date=today
        ).count()
        if used >= profile.ai_daily_limit:
            return Response(
                {"detail": f"Bugungi AI limiti tugadi ({profile.ai_daily_limit} ta xabar). Ertaga qayta urinib ko'ring."},
                status=429,
            )

        if data.get("session_id"):
            session = get_object_or_404(ChatSession, id=data["session_id"], user=user)
        else:
            session = ChatSession.objects.create(user=user, title=data["message"][:60])
        ChatMessage.objects.create(session=session, role="user", content=data["message"])

        history = [
            {"role": m.role, "content": m.content}
            for m in reversed(list(session.messages.order_by("-id")[:HISTORY_FOR_PROVIDER]))
        ]
        provider = get_provider()
        chunks = provider.stream(history, build_system_prompt())

        def save(text):
            message = ChatMessage.objects.create(
                session=session, role="assistant", content=text, model=provider.model
            )
            session.save(update_fields=["updated_at"])
            return message

        if data["stream"]:
            def events():
                yield _sse("start", {"session_id": session.id})
                parts = []
                for chunk in chunks:
                    parts.append(chunk)
                    yield _sse("delta", {"text": chunk})
                message = save("".join(parts))
                yield _sse("done", {"session_id": session.id, "message_id": message.id})

            response = StreamingHttpResponse(events(), content_type="text/event-stream")
            response["Cache-Control"] = "no-cache"
            response["X-Accel-Buffering"] = "no"
            return response

        message = save("".join(chunks))
        return Response({"session_id": session.id, "message": message_payload(message)})


class AssistantSessionListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Chat suhbatlari ro'yxati",
        responses={200: inline_serializer("ChatSessionList", {"sessions": serializers.ListField(child=serializers.DictField())})},
        tags=["assistant"],
    )
    def get(self, request):
        sessions = ChatSession.objects.filter(user=request.user)[:50]
        return Response({"sessions": [
            {"id": s.id, "title": s.title, "created_at": s.created_at, "updated_at": s.updated_at}
            for s in sessions
        ]})


class AssistantSessionMessagesView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Suhbat xabarlari",
        responses={200: inline_serializer("ChatSessionMessages", {
            "session_id": serializers.IntegerField(), "messages": serializers.ListField(child=serializers.DictField()),
        })},
        tags=["assistant"],
    )
    def get(self, request, session_id):
        session = get_object_or_404(ChatSession, id=session_id, user=request.user)
        return Response({
            "session_id": session.id,
            "messages": [message_payload(m) for m in session.messages.all()],
        })

    @extend_schema(summary="Suhbatni o'chirish", responses={204: None}, tags=["assistant"])
    def delete(self, request, session_id):
        session = get_object_or_404(ChatSession, id=session_id, user=request.user)
        session.delete()
        return Response(status=204)
