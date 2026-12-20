import base64
import json
import time
from unittest import mock

from django.test import TestCase, override_settings
from django.urls import reverse

from .models import Account

CLIENT_ID = 'test-client.apps.googleusercontent.com'


def make_id_token(**overrides):
    claims = {
        'iss': 'https://accounts.google.com',
        'aud': CLIENT_ID,
        'exp': int(time.time()) + 300,
        'email': 'anu@example.com',
        'email_verified': True,
        'given_name': 'Anu',
        'family_name': 'K',
        'name': 'Anu K',
    }
    claims.update(overrides)
    body = base64.urlsafe_b64encode(json.dumps(claims).encode()).decode().rstrip('=')
    return f'header.{body}.signature'


@override_settings(GOOGLE_CLIENT_ID=CLIENT_ID, GOOGLE_CLIENT_SECRET='secret')
class GoogleSignInTests(TestCase):
    def start(self):
        resp = self.client.get(reverse('google_login'))
        self.assertEqual(resp.status_code, 302)
        self.assertTrue(resp['Location'].startswith('https://accounts.google.com/'))
        session = self.client.session
        return session['google_oauth_state'], session['google_oauth_nonce']

    def finish(self, state, token_response):
        with mock.patch('loginSystem.google_auth._exchange_code', return_value=token_response):
            return self.client.get(reverse('google_callback'), {'state': state, 'code': 'abc'})

    def test_new_user_is_created_and_logged_in(self):
        state, nonce = self.start()
        resp = self.finish(state, {'id_token': make_id_token(nonce=nonce)})
        self.assertRedirects(resp, reverse('home'), fetch_redirect_response=False)
        user = Account.objects.get(email='anu@example.com')
        self.assertTrue(user.is_active)
        self.assertFalse(user.has_usable_password())
        self.assertEqual(self.client.session['user_id'], user.id)

    def test_existing_user_is_logged_in_without_duplicate(self):
        existing = Account.objects.create_user('Anu', 'K', 'anu', 'anu@example.com', 'pw-123456')
        state, nonce = self.start()
        self.finish(state, {'id_token': make_id_token(nonce=nonce)})
        self.assertEqual(Account.objects.count(), 1)
        self.assertEqual(self.client.session['user_id'], existing.id)

    def test_superuser_goes_to_dashboard(self):
        Account.objects.create_superuser('Anu', 'K', 'anu@example.com', 'anu', 'pw-123456')
        state, nonce = self.start()
        resp = self.finish(state, {'id_token': make_id_token(nonce=nonce)})
        self.assertRedirects(resp, reverse('dashboard'), fetch_redirect_response=False)

    def test_blocked_user_is_refused(self):
        user = Account.objects.create_user('Anu', 'K', 'anu', 'anu@example.com', 'pw-123456')
        user.is_blocked = True
        user.save()
        state, nonce = self.start()
        resp = self.finish(state, {'id_token': make_id_token(nonce=nonce)})
        self.assertRedirects(resp, reverse('login_view'), fetch_redirect_response=False)
        self.assertNotIn('user_id', self.client.session)

    def test_wrong_state_is_refused(self):
        self.start()
        resp = self.finish('forged', {'id_token': make_id_token()})
        self.assertRedirects(resp, reverse('login_view'), fetch_redirect_response=False)
        self.assertFalse(Account.objects.exists())

    def test_bad_claims_are_refused(self):
        for bad in ({'aud': 'other-app'}, {'email_verified': False},
                    {'exp': int(time.time()) - 10}, {'iss': 'evil.com'}, {'nonce': 'wrong'}):
            state, nonce = self.start()
            claims = {'nonce': nonce, **bad}
            self.finish(state, {'id_token': make_id_token(**claims)})
            self.assertFalse(Account.objects.exists(), bad)

    @override_settings(GOOGLE_CLIENT_ID='', GOOGLE_CLIENT_SECRET='')
    def test_disabled_without_keys(self):
        resp = self.client.get(reverse('google_login'))
        self.assertRedirects(resp, reverse('login_view'), fetch_redirect_response=False)
