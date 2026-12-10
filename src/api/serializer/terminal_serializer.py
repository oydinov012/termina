from rest_framework import serializers


class TerminalSerializer(serializers.Serializer):
    command = serializers.CharField(max_length=500, allow_blank=True, trim_whitespace=False)


class NanoSaveSerializer(serializers.Serializer):
    path = serializers.CharField(max_length=1024)
    # Aniq bayt chegarasi (100 KB) VFS ichida tekshiriladi
    content = serializers.CharField(max_length=100_000, allow_blank=True, trim_whitespace=False)


class OutputChunkSerializer(serializers.Serializer):
    stream = serializers.ChoiceField(choices=["out", "err", "hint"])
    text = serializers.CharField()


class TaskProgressSerializer(serializers.Serializer):
    task_id = serializers.IntegerField()
    done = serializers.IntegerField()
    total = serializers.IntegerField()
    ok = serializers.BooleanField()


class TerminalResponseSerializer(serializers.Serializer):
    output = OutputChunkSerializer(many=True)
    text = serializers.CharField(help_text="Barcha chiqish birlashtirilgan holda (ANSI ranglar bilan)")
    exit_code = serializers.IntegerField()
    events = serializers.ListField(
        child=serializers.DictField(),
        help_text="clear, nano, password_prompt, confirm_delete_account, task_started, task_result ...",
    )
    task_progress = TaskProgressSerializer(allow_null=True)
    cwd = serializers.CharField()
    current_path = serializers.CharField()
    prompt = serializers.CharField()
    structure = serializers.ListField(child=serializers.CharField())
    settings = serializers.DictField(required=False)


class NanoSaveResponseSerializer(serializers.Serializer):
    status = serializers.CharField()
    path = serializers.CharField()
    message = serializers.CharField()
    task_progress = TaskProgressSerializer(allow_null=True)
    cwd = serializers.CharField()
    current_path = serializers.CharField()
    prompt = serializers.CharField()
    structure = serializers.ListField(child=serializers.CharField())
    settings = serializers.DictField(required=False)
