import logging

from celery import shared_task
from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction

from .models import LoginNotification

logger = logging.getLogger(__name__)


@shared_task(bind=True, max_retries=3, default_retry_delay=60)
def send_login_notification(self, notification_id: int):
    """Send a scheduled login notification email once, retrying on mail errors."""
    with transaction.atomic():
        notification = (
            LoginNotification.objects.select_for_update()
            .filter(pk=notification_id)
            .first()
        )
        if notification is None:
            logger.warning(
                'LoginNotification %s not found; skipping email send.',
                notification_id,
            )
            return

        if notification.is_sent:
            logger.info(
                'LoginNotification %s already sent; skipping duplicate send.',
                notification_id,
            )
            return

        try:
            send_mail(
                subject='Login Notification',
                message=notification.message,
                from_email=settings.DEFAULT_FROM_EMAIL,
                recipient_list=[notification.email],
                fail_silently=False,
            )
        except Exception as exc:
            logger.error(
                'Failed to send LoginNotification %s to %s: %s',
                notification_id,
                notification.email,
                exc,
            )
            raise self.retry(exc=exc)

        notification.is_sent = True
        notification.save(update_fields=['is_sent'])
        logger.info(
            'Sent LoginNotification %s to %s.',
            notification_id,
            notification.email,
        )
