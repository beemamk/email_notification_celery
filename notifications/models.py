from django.conf import settings
from django.db import models


class LoginNotification(models.Model):
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name='login_notifications',
    )
    email = models.EmailField()
    message = models.TextField()
    scheduled_at = models.DateTimeField()
    is_sent = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self):
        return f'LoginNotification(id={self.pk}, email={self.email}, is_sent={self.is_sent})'
