from django.contrib.auth.models import User
from rest_framework import serializers

from .models import NotificationLog, PriceAlert


class RegisterSerializer(serializers.Serializer):
    """Registration input. Role is NEVER accepted from the client."""

    username = serializers.CharField(max_length=150)
    password = serializers.CharField(write_only=True, min_length=6, max_length=128)
    email = serializers.EmailField(required=False, allow_blank=True, default="")

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("Username already exists.")
        return value

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            password=validated_data["password"],
            email=validated_data.get("email", ""),
        )


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True)


class PriceAlertSerializer(serializers.ModelSerializer):
    route = serializers.CharField(read_only=True)

    class Meta:
        model = PriceAlert
        fields = [
            "id",
            "origin",
            "destination",
            "threshold_price",
            "status",
            "route",
            "created_at",
        ]
        read_only_fields = ["id", "status", "created_at"]

    def validate_origin(self, value):
        return self._clean_code(value, "origin")

    def validate_destination(self, value):
        return self._clean_code(value, "destination")

    def validate_threshold_price(self, value):
        if value <= 0:
            raise serializers.ValidationError("Threshold price must be positive.")
        return value

    def validate(self, attrs):
        origin = attrs.get("origin")
        destination = attrs.get("destination")
        if origin and destination and origin == destination:
            raise serializers.ValidationError(
                {"destination": "Destination must differ from origin."}
            )
        return attrs

    @staticmethod
    def _clean_code(value, field):
        code = value.strip().upper()
        if not (2 <= len(code) <= 10) or not code.isalpha():
            raise serializers.ValidationError(
                f"{field} must be a 2-10 letter airport code, e.g. 'DEL'."
            )
        return code


class NotificationLogSerializer(serializers.ModelSerializer):
    route = serializers.CharField(source="alert.route", read_only=True)

    class Meta:
        model = NotificationLog
        fields = ["id", "route", "triggered_price", "message", "notified_at"]
