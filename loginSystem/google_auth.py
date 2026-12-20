"""Sign in with Google (OAuth 2.0 / OpenID Connect authorization-code flow).

Only the Python standard library is used, so no new packages are needed.

Flow:
  1. google_login    -> redirects the browser to Google's consent screen.
  2. google_callback -> Google sends the browser back with a one-time `code`.
     We exchange it (server to server, over TLS) for an ID token, check the
     token's claims, then log in the matching Account, creating one if this
     email has never been seen before.

Setup: create an OAuth client ID ("Web application") in Google Cloud Console,
add  <your-site>/accounts/google/callback/  as an authorised redirect URI, and
put GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in the .env file.
The button always shows; without the keys it explains that Google sign-in
is not set up yet.
"""

import base64
import json
import secrets
import time
import urllib.error
import urllib.parse
import urllib.request

from django.conf import settings
from django.contrib import messages
from django.contrib.auth import login
from django.shortcuts import redirect
from django.urls import reverse

from .models import Account

AUTH_URL = 'https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_URL = 'https://oauth2.googleapis.com/token'
VALID_ISSUERS = ('accounts.google.com', 'https://accounts.google.com')
SESSION_STATE_KEY = 'google_oauth_state'
SESSION_NONCE_KEY = 'google_oauth_nonce'
BACKEND = 'loginSystem.backends.CustomAuthenticationBackend'


class GoogleAuthError(Exception):
    pass


def google_enabled():
    return bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET)


def _redirect_uri(request):
    return request.build_absolute_uri(reverse('google_callback'))


def google_login(request):
    if not google_enabled():
        messages.info(request, 'Google sign-in is not set up yet. Please sign in with your email and password for now.')
        return redirect('login_view')

    state = secrets.token_urlsafe(32)
    nonce = secrets.token_urlsafe(32)
    request.session[SESSION_STATE_KEY] = state
    request.session[SESSION_NONCE_KEY] = nonce

    params = {
        'client_id': settings.GOOGLE_CLIENT_ID,
        'redirect_uri': _redirect_uri(request),
        'response_type': 'code',
        'scope': 'openid email profile',
        'state': state,
        'nonce': nonce,
        'prompt': 'select_account',
    }
    return redirect(f'{AUTH_URL}?{urllib.parse.urlencode(params)}')


def _exchange_code(request, code):
    """Swap the one-time code for tokens. Returns the token response dict."""
    data = urllib.parse.urlencode({
        'code': code,
        'client_id': settings.GOOGLE_CLIENT_ID,
        'client_secret': settings.GOOGLE_CLIENT_SECRET,
        'redirect_uri': _redirect_uri(request),
        'grant_type': 'authorization_code',
    }).encode()
    req = urllib.request.Request(TOKEN_URL, data=data, method='POST')
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return json.loads(resp.read().decode())
    except (urllib.error.URLError, ValueError) as exc:
        raise GoogleAuthError(f'token exchange failed: {exc}') from exc


def _decode_id_token(id_token):
    """Read the ID token's claims.

    The token came straight from Google's token endpoint over TLS in exchange
    for our client secret, so OpenID Connect (Core 1.0, section 3.1.3.7) lets us
    trust it without checking the signature. The claims are still checked.
    """
    try:
        payload = id_token.split('.')[1]
        payload += '=' * (-len(payload) % 4)
        return json.loads(base64.urlsafe_b64decode(payload))
    except (IndexError, ValueError, AttributeError) as exc:
        raise GoogleAuthError('malformed ID token') from exc


def _verified_claims(token_response, expected_nonce):
    claims = _decode_id_token(token_response.get('id_token'))
    if claims.get('iss') not in VALID_ISSUERS:
        raise GoogleAuthError('wrong issuer')
    if claims.get('aud') != settings.GOOGLE_CLIENT_ID:
        raise GoogleAuthError('token was issued for another app')
    if int(claims.get('exp', 0)) < time.time():
        raise GoogleAuthError('token expired')
    if not expected_nonce or claims.get('nonce') != expected_nonce:
        raise GoogleAuthError('nonce mismatch')
    if not claims.get('email') or claims.get('email_verified') not in (True, 'true'):
        raise GoogleAuthError('Google email is not verified')
    return claims


def _get_or_create_account(claims):
    email = Account.objects.normalize_email(claims['email'])
    user = Account.objects.filter(email__iexact=email).first()
    if user is not None:
        # Google has verified this address, so an account still waiting for
        # its email OTP can be activated.
        if not user.is_active and not user.is_blocked:
            user.is_active = True
            user.save(update_fields=['is_active'])
        return user

    first_name = (claims.get('given_name') or '')[:50]
    last_name = (claims.get('family_name') or '')[:50]
    username = (claims.get('name') or first_name or email.split('@')[0])[:50]
    user = Account.objects.create_user(
        first_name=first_name,
        last_name=last_name,
        username=username,
        email=email,
        password=None,  # Google-only account: no usable password until reset
    )
    user.is_active = True
    user.save(update_fields=['is_active'])
    return user


def google_callback(request):
    expected_state = request.session.pop(SESSION_STATE_KEY, None)
    expected_nonce = request.session.pop(SESSION_NONCE_KEY, None)

    if request.GET.get('error'):
        messages.info(request, 'Google sign-in was cancelled')
        return redirect('login_view')

    state = request.GET.get('state')
    code = request.GET.get('code')
    if not google_enabled() or not code or not expected_state or not state \
            or not secrets.compare_digest(state, expected_state):
        messages.error(request, 'Google sign-in failed, please try again')
        return redirect('login_view')

    try:
        claims = _verified_claims(_exchange_code(request, code), expected_nonce)
        user = _get_or_create_account(claims)
    except GoogleAuthError:
        messages.error(request, 'Google sign-in failed, please try again')
        return redirect('login_view')

    if user.is_blocked or not user.is_active:
        messages.info(request, 'Your account is blocked, Please try later')
        return redirect('login_view')

    login(request, user, backend=BACKEND)
    # The rest of the site reads the logged-in user from this session key.
    request.session['user_id'] = user.id
    if user.is_superuser:
        return redirect('dashboard')
    return redirect('home')
