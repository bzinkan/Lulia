"""Connection scopes, token handling and endpoint behavior without live Google credentials."""
import unittest
from datetime import datetime, timezone
from unittest.mock import patch
from urllib.parse import parse_qs, urlsplit

from cryptography.fernet import Fernet

from src.lms_agents.tools import google_connections as connections


class GoogleConnectionTests(unittest.TestCase):
    def setUp(self):
        self.env = {
            "GOOGLE_DRIVE_INTEGRATION_ENABLED": "true",
            "GOOGLE_DRIVE_INTEGRATION_CLIENT_ID": "drive-client",
            "GOOGLE_DRIVE_INTEGRATION_CLIENT_SECRET": "drive-secret",
            "GOOGLE_CLASSROOM_INTEGRATION_ENABLED": "true",
            "GOOGLE_CLASSROOM_INTEGRATION_CLIENT_ID": "classroom-client",
            "GOOGLE_CLASSROOM_INTEGRATION_CLIENT_SECRET": "classroom-secret",
            "GOOGLE_OAUTH_CLIENT_ID": "identity-client",
            "GOOGLE_INTEGRATION_ENCRYPTION_KEY": Fernet.generate_key().decode(),
            "API_URL": "https://api.example.org",
        }

    def test_separate_provider_configuration_and_default_off(self):
        self.assertFalse(connections.provider_enabled("drive", {}))
        self.assertTrue(connections.provider_enabled("drive", self.env))
        self.assertTrue(connections.provider_enabled("classroom", self.env))
        shared = {**self.env, "GOOGLE_CLASSROOM_INTEGRATION_CLIENT_ID": "drive-client"}
        self.assertFalse(connections.provider_enabled("drive", shared))
        self.assertFalse(connections.provider_enabled("classroom", shared))

    def test_production_rejects_insecure_callbacks_and_missing_encryption(self):
        insecure = {**self.env, "ENVIRONMENT": "production", "API_URL": "http://api.example.org"}
        self.assertFalse(connections.provider_enabled("drive", insecure))
        self.assertFalse(connections.provider_enabled("drive", {
            **self.env, "GOOGLE_INTEGRATION_ENCRYPTION_KEY": "",
        }))

    def test_consent_grants_narrow_scopes_and_s256(self):
        config = connections.provider_config("drive", self.env)
        url = connections.authorization_url(config, "state", "nonce", "verifier", False)
        args = parse_qs(urlsplit(url).query)
        self.assertEqual({"openid", "email", connections.DRIVE_FILE}, set(args["scope"][0].split()))
        self.assertEqual(["false"], args.get("include_granted_scopes", ["false"]))
        self.assertEqual(["S256"], args["code_challenge_method"])
        self.assertNotIn("verifier", url)
        self.assertNotIn("drive-secret", url)
        self.assertEqual(["https://api.example.org/api/v1/integrations/google/drive/callback"], args["redirect_uri"])

    def test_classroom_write_scope_requires_explicit_request(self):
        config = connections.provider_config("classroom", self.env)
        for requested in (False, True):
            url = connections.authorization_url(config, "state", "nonce", "verifier", requested)
            args = parse_qs(urlsplit(url).query)
            expected = {"openid", "email", connections.CLASSROOM_COURSES_READ,
                        "https://www.googleapis.com/auth/classroom.student-submissions.students.readonly"}
            if requested:
                expected.add(connections.CLASSROOM_WORK_WRITE)
            self.assertEqual(expected, set(args["scope"][0].split()))
            self.assertEqual(["false"], args.get("include_granted_scopes", ["false"]))

    def test_missing_scope_and_missing_offline_grant_are_rejected(self):
        now = datetime(2026, 11, 24, tzinfo=timezone.utc)
        config = connections.provider_config("drive", self.env)
        payload = {"access_token": "access", "expires_in": 3600, "scope": "openid email"}
        with self.assertRaisesRegex(connections.GoogleConnectionError, "permission"):
            connections.token_from_response(config, payload, False, now)
        payload["scope"] += " " + connections.DRIVE_FILE
        with self.assertRaisesRegex(connections.GoogleConnectionError, "offline"):
            connections.token_from_response(config, payload, False, now)

    def test_google_grant_uses_only_allowlisted_tokens_and_is_encrypted(self):
        now = datetime(2026, 11, 24, tzinfo=timezone.utc)
        config = connections.provider_config("drive", self.env)
        payload = {
            "access_token": "private-access", "refresh_token": "private-refresh",
            "expires_in": 3600, "scope": f"openid email {connections.DRIVE_FILE}", "id_token": "id",
        }
        token, scopes = connections.token_from_response(config, payload, False, now)
        with patch.dict("os.environ", self.env, clear=True):
            encrypted = connections.encrypt_tokens(token)
            self.assertNotIn("private-refresh", encrypted)
            self.assertEqual(token, connections.decrypt_tokens(encrypted))
        self.assertNotIn("id_token", token)
        self.assertIn(connections.DRIVE_FILE, scopes)

    def test_status_exposes_no_credential_data(self):
        connection = {
            "email": "teacher@school.test", "granted_scopes": [connections.CLASSROOM_WORK_WRITE],
            "status": "reconnect", "daily_enabled": True, "timezone": "America/New_York",
            "last_success_at": None, "encrypted_tokens": "secret", "revision": "secret-revision",
        }
        state = connections.public_status(True, connection)
        self.assertFalse(state["connected"])
        self.assertFalse(state["can_write"])
        self.assertEqual("reconnect", state["status"])
        self.assertEqual("teacher@school.test", state["email"])
        self.assertNotIn("secret", str(state))



async def _run_inline(call, *args):
    return call(*args)


def _resolve(coroutine):
    try:
        coroutine.send(None)
    except StopIteration as done:
        return done.value
    finally:
        coroutine.close()
    raise AssertionError("The test stub unexpectedly suspended.")


class GoogleTokenRefreshTests(unittest.TestCase):
    def setUp(self):
        self.config = connections.ProviderConfig("drive", "drive-client", "secret", "https://api.example.org")
        self.row = {"revision": "current", "encrypted_tokens": "original", "status": "connected", "granted_scopes": []}
        self.token = {"access_token": "old", "refresh_token": "refresh", "expires_at": "2024-01-01T06:00:00+00:00"}

    def test_stale_revision_never_reads_saved_token(self):
        with (
            patch.object(connections.asyncio, 'to_thread', _run_inline),
            patch.object(connections, 'require_provider', return_value=self.config),
            patch.object(connections, "_load_connection", return_value=self.row),
            patch.object(connections, "decrypt_tokens") as decrypt,
        ):
            with self.assertRaises(connections.GoogleConnectionError) as error:
                _resolve(connections.get_access_token("teacher", "drive", expected_revision="previous"))
        self.assertEqual("stale", error.exception.code)
        decrypt.assert_not_called()

    def test_disconnect_during_refresh_does_not_reintroduce_access(self):
        from unittest.mock import AsyncMock

        request = AsyncMock(return_value={"access_token": "new", "expires_in": 3600})
        with (
            patch.object(connections.asyncio, 'to_thread', _run_inline),
            patch.object(connections, 'require_provider', return_value=self.config),
            patch.object(connections, "_load_connection", side_effect=[self.row, None]),
            patch.object(connections, "decrypt_tokens", return_value=self.token),
            patch.object(connections, "encrypt_tokens", return_value="new-ciphertext"),
            patch.object(connections, "_update_if_current", return_value=False) as update,
            patch.object(connections, "_token_request", request),
        ):
            with self.assertRaises(connections.GoogleConnectionError) as error:
                _resolve(connections.get_access_token("teacher", "drive"))
        self.assertEqual("disconnected", error.exception.code)
        update.assert_called_once_with("teacher", "drive", self.row, "new-ciphertext", "connected")
        request.assert_awaited_once()

    def test_revoked_grant_is_reported_as_reconnect(self):
        from unittest.mock import AsyncMock

        revoked = connections.GoogleConnectionError("reconnect", "Expired")
        with (
            patch.object(connections.asyncio, 'to_thread', _run_inline),
            patch.object(connections, 'require_provider', return_value=self.config),
            patch.object(connections, "_load_connection", return_value=self.row),
            patch.object(connections, "decrypt_tokens", return_value=self.token),
            patch.object(connections, "_token_request", AsyncMock(side_effect=revoked)),
            patch.object(connections, "_update_if_current", return_value=True) as update,
        ):
            with self.assertRaises(connections.GoogleConnectionError) as error:
                _resolve(connections.get_access_token("teacher", "drive"))
        self.assertEqual("reconnect", error.exception.code)
        update.assert_called_once_with("teacher", "drive", self.row, "original", "reconnect")

    def test_refresh_that_loses_a_granted_scope_requires_reconnect(self):
        from unittest.mock import AsyncMock

        reduced = {"access_token": "new", "expires_in": 3600, "scope": "openid email"}
        self.row["granted_scopes"] = [connections.DRIVE_FILE]
        with (
            patch.object(connections.asyncio, "to_thread", _run_inline),
            patch.object(connections, "require_provider", return_value=self.config),
            patch.object(connections, "_load_connection", return_value=self.row),
            patch.object(connections, "decrypt_tokens", return_value=self.token),
            patch.object(connections, "encrypt_tokens", return_value="new-ciphertext"),
            patch.object(connections, "_token_request", AsyncMock(return_value=reduced)),
            patch.object(connections, "_update_if_current", return_value=True) as update,
        ):
            with self.assertRaises(connections.GoogleConnectionError) as error:
                _resolve(connections.get_access_token("teacher", "drive"))
        self.assertEqual("reconnect", error.exception.code)
        update.assert_called_once_with("teacher", "drive", self.row, "original", "reconnect")
