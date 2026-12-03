from datetime import timedelta
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import timezone
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import LoginNotification
from .tasks import send_login_notification

User = get_user_model()


class LoginAPITests(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='alice',
            email='alice@example.com',
            password='strong-password-123',
        )
        self.other_user = User.objects.create_user(
            username='bob',
            email='bob@example.com',
            password='other-password-123',
        )
        self.login_url = reverse('api-login')
        self.notifications_url = reverse('api-login-notifications')

    @patch('notifications.tasks.send_login_notification.apply_async')
    def test_login_success_schedules_notification(self, mock_apply_async):
        before = timezone.now()
        with self.captureOnCommitCallbacks(execute=True):
            response = self.client.post(
                self.login_url,
                {'username': 'alice', 'password': 'strong-password-123'},
                format='json',
            )
        after = timezone.now()

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertIn('token', response.data)
        self.assertEqual(response.data['message'], 'Login successful')
        self.assertEqual(response.data['notification'], 'Email scheduled after 1 hour')

        self.assertEqual(LoginNotification.objects.count(), 1)
        notif = LoginNotification.objects.get()
        self.assertEqual(notif.user, self.user)
        self.assertEqual(notif.email, 'alice@example.com')
        self.assertFalse(notif.is_sent)
        self.assertGreaterEqual(notif.scheduled_at, before + timedelta(hours=1))
        self.assertLessEqual(notif.scheduled_at, after + timedelta(hours=1))

        mock_apply_async.assert_called_once_with(args=[notif.id], countdown=3600)

    def test_login_invalid_credentials_returns_401_and_creates_no_notification(self):
        response = self.client.post(
            self.login_url,
            {'username': 'alice', 'password': 'wrong-password'},
            format='json',
        )
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)
        self.assertEqual(LoginNotification.objects.count(), 0)

    def test_login_notifications_list_requires_auth_and_filters_by_user(self):
        unauth_response = self.client.get(self.notifications_url)
        self.assertEqual(unauth_response.status_code, status.HTTP_401_UNAUTHORIZED)

        alice_notif = LoginNotification.objects.create(
            user=self.user,
            email=self.user.email,
            message='Alice logged in',
            scheduled_at=timezone.now() + timedelta(hours=1),
        )
        LoginNotification.objects.create(
            user=self.other_user,
            email=self.other_user.email,
            message='Bob logged in',
            scheduled_at=timezone.now() + timedelta(hours=1),
        )

        token, _ = Token.objects.get_or_create(user=self.user)
        self.client.credentials(HTTP_AUTHORIZATION=f'Token {token.key}')
        auth_response = self.client.get(self.notifications_url)

        self.assertEqual(auth_response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(auth_response.data), 1)
        self.assertEqual(auth_response.data[0]['id'], alice_notif.id)
        self.assertEqual(auth_response.data[0]['email'], 'alice@example.com')


@override_settings(EMAIL_BACKEND='django.core.mail.backends.locmem.EmailBackend')
class SendLoginNotificationTaskTests(TestCase):
    def setUp(self):
        self.user = User.objects.create_user(
            username='charlie',
            email='charlie@example.com',
            password='password-123',
        )
        self.notification = LoginNotification.objects.create(
            user=self.user,
            email=self.user.email,
            message='You logged in at 2026-12-03T12:00:00+00:00.',
            scheduled_at=timezone.now() + timedelta(hours=1),
            is_sent=False,
        )

    def test_send_login_notification_sends_once_and_marks_sent(self):
        send_login_notification(self.notification.id)

        self.notification.refresh_from_db()
        self.assertTrue(self.notification.is_sent)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ['charlie@example.com'])
        self.assertEqual(mail.outbox[0].subject, 'Login Notification')

        # Second invocation must not send a duplicate email.
        send_login_notification(self.notification.id)
        self.assertEqual(len(mail.outbox), 1)
