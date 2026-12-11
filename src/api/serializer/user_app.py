from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from drf_spectacular.utils import extend_schema_field
from rest_framework import serializers

from apps.shell import terminarc
from apps.task.models import Profile

User = get_user_model()


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True)

    class Meta:
        model = User
        fields = ("username", "email", "password")

    def validate_username(self, value):
        # Username yo'lda ishlatiladi: /home/<username>
        if "/" in value or value in (".", ".."):
            raise serializers.ValidationError("Username'da '/' bo'lishi mumkin emas.")
        return value

    def validate_password(self, value):
        validate_password(value)
        return value

    def validate_email(self, value):
        if value and User.objects.filter(email__iexact=value).exists():
            raise serializers.ValidationError("Bu email allaqachon ro'yxatdan o'tgan.")
        return value

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            email=validated_data.get("email"),
            password=validated_data["password"],
        )


class UserSerializer(serializers.ModelSerializer):
    """Faqat ism va familiya o'zgaradi. Username o'zgarmaydi, parol: passwd, email: termina email."""

    class Meta:
        model = User
        fields = ("username", "first_name", "last_name", "email")
        read_only_fields = ("username", "email")


class AccountDeleteSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


class PasswordChangeSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)
    new_password_confirm = serializers.CharField(write_only=True, required=False)

    def validate(self, attrs):
        confirm = attrs.get("new_password_confirm")
        if confirm is not None and confirm != attrs["new_password"]:
            raise serializers.ValidationError({"new_password_confirm": "Parollar mos kelmadi."})
        return attrs


class ProfilSerailizer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True)
    email = serializers.CharField(source="user.email", read_only=True)
    full_name = serializers.CharField(source="user.get_full_name", read_only=True)
    settings = serializers.SerializerMethodField()

    class Meta:
        model = Profile
        fields = (
            "username", "email", "full_name", "level", "xp", "success_streak", "failed_attempts",
            "total_completed_tasks", "settings", "ai_daily_limit", "created_at", "updated_at",
        )

    @extend_schema_field(serializers.DictField())
    def get_settings(self, obj):
        return terminarc.merged(obj.settings)


class SettingsSerializer(serializers.Serializer):
    theme = serializers.ChoiceField(choices=terminarc.CHOICES["theme"], required=False)
    font_size = serializers.IntegerField(min_value=terminarc.FONT_RANGE[0], max_value=terminarc.FONT_RANGE[1], required=False)
    lang = serializers.ChoiceField(choices=terminarc.CHOICES["lang"], required=False)
    hints = serializers.ChoiceField(choices=terminarc.CHOICES["hints"], required=False)
    prompt_color = serializers.ChoiceField(choices=terminarc.CHOICES["prompt_color"], required=False)
