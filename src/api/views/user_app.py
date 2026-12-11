from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import serializers
from rest_framework import generics, status
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from api.serializer.user_app import (
    AccountDeleteSerializer,
    PasswordChangeSerializer,
    ProfilSerailizer,
    RegisterSerializer,
    SettingsSerializer,
    UserSerializer,
)
from apps.shell import terminarc
from apps.task.models import EmailChangeRequest, Profile

User = get_user_model()


def tokens_for(user):
    refresh = RefreshToken.for_user(user)
    return {"refresh": str(refresh), "access": str(refresh.access_token)}


class RegisterView(generics.CreateAPIView):
    queryset = User.objects.all()
    permission_classes = (AllowAny,)
    serializer_class = RegisterSerializer

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()  # Profil va workspace signal orqali yaratiladi
        return Response(
            {"user": serializer.data, **tokens_for(user), "message": "Foydalanuvchi muvaffaqiyatli yaratildi."},
            status=status.HTTP_201_CREATED,
        )


class ProfileListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ProfilSerailizer

    def get_queryset(self):
        Profile.objects.get_or_create(user=self.request.user)
        return Profile.objects.filter(user=self.request.user).select_related("user")


class ProfileUpdateDeleteView(generics.RetrieveUpdateDestroyAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UserSerializer

    def get_throttles(self):
        # Faqat hisobni o'chirishda parol tekshiriladi, shuning uchun qattiq cheklov shunda
        self.throttle_scope = "password" if self.request.method == "DELETE" else None
        return super().get_throttles()

    def get_object(self):
        return self.request.user

    @extend_schema(request=AccountDeleteSerializer, responses={200: None})
    def delete(self, request, *args, **kwargs):
        serializer = AccountDeleteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if serializer.validated_data["username"] != user.username or not user.check_password(
            serializer.validated_data["password"]
        ):
            return Response({"detail": "Username yoki parol noto'g'ri."}, status=status.HTTP_400_BAD_REQUEST)
        user.delete()
        return Response({"detail": "Foydalanuvchi hisobi muvaffaqiyatli o'chirildi!"}, status=status.HTTP_200_OK)


class PasswordChangeView(APIView):
    """`passwd` buyrug'i ochgan oynadan keladi. Parol buyruq qatoriga va tarixga tushmaydi."""

    permission_classes = [IsAuthenticated]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "password"

    @extend_schema(
        request=PasswordChangeSerializer,
        responses={200: inline_serializer("PasswordChangeResponse", {
            "detail": serializers.CharField(), "access": serializers.CharField(), "refresh": serializers.CharField(),
        })},
        tags=["auth"],
    )
    def post(self, request):
        serializer = PasswordChangeSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if not user.check_password(serializer.validated_data["current_password"]):
            return Response(
                {"detail": "passwd: Authentication token manipulation error", "message": "Joriy parol noto'g'ri."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        try:
            validate_password(serializer.validated_data["new_password"], user)
        except ValidationError as exc:
            return Response({"new_password": list(exc.messages)}, status=status.HTTP_400_BAD_REQUEST)
        user.set_password(serializer.validated_data["new_password"])
        user.save(update_fields=["password"])
        # CHECK_REVOKE_TOKEN=True: eski tokenlar parol xeshi o'zgargani uchun endi ishlamaydi
        return Response({"detail": "passwd: password updated successfully", **tokens_for(user)})


class EmailConfirmView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    @extend_schema(tags=["auth"], responses={200: None})
    def get(self, request, token):
        with transaction.atomic():
            req = EmailChangeRequest.objects.select_for_update().select_related("user").filter(token=token).first()
            if req is None or req.expires_at < timezone.now():
                return Response({"detail": "Havola yaroqsiz yoki muddati o'tgan."}, status=400)
            if User.objects.filter(email__iexact=req.new_email).exclude(pk=req.user_id).exists():
                req.delete()
                return Response({"detail": "Bu email boshqa foydalanuvchiga tegishli."}, status=400)
            req.user.email = req.new_email
            req.user.save(update_fields=["email"])
            EmailChangeRequest.objects.filter(user=req.user).delete()
        return Response({"detail": f"Email {req.new_email} ga o'zgartirildi."})


class SettingsView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: SettingsSerializer}, tags=["profile"])
    def get(self, request):
        profile, _ = Profile.objects.get_or_create(user=request.user)
        return Response(terminarc.merged(profile.settings))

    @extend_schema(request=SettingsSerializer, responses={200: SettingsSerializer}, tags=["profile"])
    def patch(self, request):
        serializer = SettingsSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        profile, _ = Profile.objects.get_or_create(user=request.user)
        profile.settings = terminarc.merged({**terminarc.merged(profile.settings), **serializer.validated_data})
        profile.save(update_fields=["settings", "updated_at"])
        return Response(profile.settings)
