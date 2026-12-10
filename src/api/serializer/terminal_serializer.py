from rest_framework import serializers


class TerminalSerializer(serializers.Serializer):
    command = serializers.CharField(max_length=500, allow_blank=True, trim_whitespace=False)
    color = serializers.BooleanField(
        default=False, help_text="true bo'lsa, chiqishga ANSI ranglar qo'shiladi (xterm.js uchun)"
    )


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
    output = serializers.CharField(help_text="Barcha chiqish bitta matn ko'rinishida")
    chunks = OutputChunkSerializer(many=True, help_text="Chiqish oqimlar bo'yicha: out, err, hint")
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
    result = serializers.DictField(help_text="Eski frontend bilan moslik uchun")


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
