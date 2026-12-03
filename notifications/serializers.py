from rest_framework import serializers

from .models import LoginNotification


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField()
    password = serializers.CharField(write_only=True, trim_whitespace=False)


class LoginNotificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = LoginNotification
        fields = ['id', 'email', 'message', 'scheduled_at', 'is_sent', 'created_at']
        read_only_fields = fields
