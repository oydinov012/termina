from drf_spectacular.utils import OpenApiParameter, extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.serializer.terminal_serializer import (
    NanoSaveResponseSerializer,
    NanoSaveSerializer,
    TerminalResponseSerializer,
    TerminalSerializer,
)
from apps.shell import registry
from apps.terminal import services
from apps.terminal.models import CommandHistory


def base_url(request):
    return request.build_absolute_uri("/")


class TerminalView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "terminal"

    @extend_schema(
        summary="Terminal buyrug'ini bajarish",
        request=TerminalSerializer,
        responses={200: TerminalResponseSerializer},
        tags=["terminal"],
    )
    def post(self, request):
        data = request.data
        # Eski frontend nano'ni shu manzilga {"type": "nano_save", "path", "content"} bilan saqlaydi
        if data.get("type") == "nano_save" or ("command" not in data and "path" in data and "content" in data):
            return NanoSaveView().save(request)
        serializer = TerminalSerializer(data=data)
        serializer.is_valid(raise_exception=True)
        return Response(services.run_command(
            request.user, serializer.validated_data["command"], base_url(request),
            color=serializer.validated_data["color"],
        ))


class NanoSaveView(APIView):
    permission_classes = [IsAuthenticated]
    throttle_scope = "terminal"

    @extend_schema(
        summary="nano'da faylni saqlash (Ctrl+O)",
        request=NanoSaveSerializer,
        responses={200: NanoSaveResponseSerializer},
        tags=["terminal"],
    )
    def post(self, request):
        return self.save(request)

    def save(self, request):
        serializer = NanoSaveSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data, error = services.save_file(
            request.user, serializer.validated_data["path"], serializer.validated_data["content"],
            base_url(request),
        )
        if error:
            return Response({"status": "error", "detail": error}, status=400)
        return Response(data)


class HistoryView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Oxirgi buyruqlar (↑/↓ uchun)",
        parameters=[OpenApiParameter("limit", int, description="Standart 100, maksimum 1000")],
        responses={200: inline_serializer("HistoryResponse", {"lines": serializers.ListField(child=serializers.CharField())})},
        tags=["terminal"],
    )
    def get(self, request):
        try:
            limit = max(1, min(int(request.query_params.get("limit", 100)), CommandHistory.LIMIT))
        except ValueError:
            limit = 100
        lines = list(
            CommandHistory.objects.filter(user=request.user).order_by("-id").values_list("line", flat=True)[:limit]
        )
        return Response({"lines": list(reversed(lines))})


class CommandsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Buyruqlar ro'yxati (avtoto'ldirish va yordam uchun)",
        responses={200: inline_serializer("CommandsResponse", {
            "commands": serializers.ListField(child=serializers.DictField()),
        })},
        tags=["terminal"],
    )
    def get(self, request):
        return Response({
            "commands": [
                {"name": s.name, "summary": s.summary, "usage": s.usage, "group": s.group, "examples": list(s.examples)}
                for s in registry.all_commands()
            ]
        })


class CompleteView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Tab bilan avtoto'ldirish",
        parameters=[OpenApiParameter("line", str, description="Kursorgacha bo'lgan buyruq qatori")],
        responses={200: inline_serializer("CompleteResponse", {"matches": serializers.ListField(child=serializers.CharField())})},
        tags=["terminal"],
    )
    def get(self, request):
        line = request.query_params.get("line", "")[:500]
        return Response({"matches": services.complete(request.user, line)[:100]})
