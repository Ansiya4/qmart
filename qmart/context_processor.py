from django.conf import settings


def auth_context(request):
    return {
        'user': request.user,
        'google_login_enabled': bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
    }
