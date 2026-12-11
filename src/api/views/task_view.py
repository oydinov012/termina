from django.shortcuts import get_object_or_404
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from api.serializer.task_serializer import TaskCheckSerializer
from apps.shell.checker import format_target
from apps.task.models import Task
from apps.task.services import TaskEngine
from apps.terminal import services


def task_payload(task):
    template = task.template
    return {
        "task_id": task.id,
        "title": task.title,
        "description": task.description,
        "level": task.level,
        "xp": task.xp,
        "status": task.status,
        "structure": task.target_structure,
        "formatted_structure": "\n".join(format_target(task.target_structure)),
        "expected_output": task.expected_output,
        "template": {
            "id": template.id,
            "type": template.type,
            "difficulty": template.difficulty,
        } if template else None,
        "categories": [
            {"id": c.id, "name": c.name, "slug": c.slug} for c in template.categories.all()
        ] if template else [],
    }


class TaskView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Yangi topshiriq olish (terminalda: task new)",
        responses={200: inline_serializer("TaskRetrieveResponse", {
            "task_id": serializers.IntegerField(),
            "title": serializers.CharField(),
            "description": serializers.CharField(),
            "level": serializers.IntegerField(),
            "xp": serializers.IntegerField(),
            "status": serializers.CharField(),
            "structure": serializers.DictField(),
            "formatted_structure": serializers.CharField(),
        })},
        tags=["task"],
    )
    def get(self, request):
        try:
            task = TaskEngine.generate(request.user)
        except ValueError:
            return Response({"detail": "Hozircha topshiriqlar yo'q."}, status=404)
        return Response(task_payload(task))

    @extend_schema(
        summary="Topshiriqni tekshirish (terminalda: task check <id>)",
        request=TaskCheckSerializer,
        responses={200: inline_serializer("TaskCheckResponse", {
            "status": serializers.CharField(),
            "done": serializers.IntegerField(),
            "total": serializers.IntegerField(),
            "missing": serializers.ListField(child=serializers.CharField()),
        })},
        tags=["task"],
    )
    def post(self, request):
        serializer = TaskCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        task = get_object_or_404(Task, id=serializer.validated_data["task_id"], user=request.user)
        if task.status == "completed":
            return Response({"status": "already_completed", "message": "Bu topshiriq allaqachon bajarilgan."})
        if task.status == "pending":
            return Response(
                {"status": "error", "message": f"Avval terminalda `task start {task.id}` buyrug'ini bajaring."},
                status=400,
            )
        result = services.run_command(request.user, f" task check {task.id}")
        event = next((e for e in result["events"] if e["type"] == "task_result"), None)
        if event is None:
            return Response({"status": "error", "message": result["output"]}, status=400)
        profile = request.user.profile
        return Response({
            "status": "correct" if event["ok"] else "wrong",
            "done": event["done"],
            "total": event["total"],
            "missing": event["missing"],
            "xp": profile.xp,
            "level": profile.level,
        })


class TaskListView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        summary="Foydalanuvchi topshiriqlari",
        responses={200: inline_serializer("TaskListResponse", {"tasks": serializers.ListField(child=serializers.DictField())})},
        tags=["task"],
    )
    def get(self, request):
        tasks = Task.objects.filter(user=request.user).select_related("template").order_by("-id")[:50]
        return Response({"tasks": [task_payload(t) for t in tasks]})
