import logging

from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from ..serializers import LoginSerializer, RegisterSerializer

logger = logging.getLogger("pulse.auth")


def _auth_payload(user) -> dict:
    """Standard auth success body: username, JWT access token, role."""
    refresh = RefreshToken.for_user(user)
    return {
        "username": user.username,
        "access": str(refresh.access_token),
        "role": user.profile.role,
    }


class RegisterView(APIView):
    """POST /api/auth/register/ — public. Role always defaults to USER."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)  # 400 on duplicate/invalid
        user = serializer.save()
        logger.info("User registered: %s", user.username)
        return Response(_auth_payload(user), status=status.HTTP_201_CREATED)


class LoginView(APIView):
    """POST /api/auth/login/ — public. Returns fresh JWT or 401."""

    authentication_classes = []
    permission_classes = []

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = authenticate(
            username=serializer.validated_data["username"],
            password=serializer.validated_data["password"],
        )
        if user is None:
            logger.warning(
                "Failed login attempt for username=%s",
                serializer.validated_data["username"],
            )
            return Response(
                {"error": {"code": 401, "message": "Invalid credentials.", "details": None}},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        logger.info("User logged in: %s", user.username)
        return Response(_auth_payload(user), status=status.HTTP_200_OK)
