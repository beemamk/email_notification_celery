from django.urls import path

from .views import LoginNotificationListView, LoginView

urlpatterns = [
    path('login/', LoginView.as_view(), name='api-login'),
    path(
        'login-notifications/',
        LoginNotificationListView.as_view(),
        name='api-login-notifications',
    ),
]
