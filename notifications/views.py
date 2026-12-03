from datetime import timedelta

from django.contrib.auth import authenticate
from django.db import transaction
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.authtoken.models import Token
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import LoginNotification
from .serializers import LoginNotificationSerializer, LoginSerializer
from .tasks import send_login_notification


class LoginView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        username = serializer.validated_data['username']
        password = serializer.validated_data['password']
        user = authenticate(request, username=username, password=password)
        if user is None:
            return Response(
                {'detail': 'Invalid credentials.'},
                status=status.HTTP_401_UNAUTHORIZED,
            )

        if not user.email:
            return Response(
                {'detail': 'User email is required for notification.'},
                status=status.HTTP_400_BAD_REQUEST,
            )

        token, _ = Token.objects.get_or_create(user=user)
        now = timezone.now()
        scheduled_at = now + timedelta(hours=1)
        message = f'You logged in at {now.isoformat()}.'

        with transaction.atomic():
            notification = LoginNotification.objects.create(
                user=user,
                email=user.email,
                message=message,
                scheduled_at=scheduled_at,
                is_sent=False,
            )
            transaction.on_commit(
                lambda nid=notification.id: send_login_notification.apply_async(
                    args=[nid],
                    countdown=3600,
                )
            )

        return Response(
            {
                'token': token.key,
                'message': 'Login successful',
                'notification': 'Email scheduled after 1 hour',
            },
            status=status.HTTP_200_OK,
        )


class LoginNotificationListView(generics.ListAPIView):
    permission_classes = [IsAuthenticated]
    serializer_class = LoginNotificationSerializer

    def get_queryset(self):
        return LoginNotification.objects.filter(user=self.request.user).order_by(
            '-created_at'
        )
