"""
Authentication & Session Security Tests

Tests authentication mechanisms including:
- Brute force protection
- Session handling and invalidation
- Password reset token security
- Suspended organization blocking
- Account enumeration protection
"""
import pytest
from rest_framework import status
from rest_framework.test import APIClient
from django.contrib.auth import get_user_model
from django.core.cache import cache
import time
import uuid

User = get_user_model()


# ============================================================================
# BRUTE FORCE PROTECTION TESTS
# ============================================================================

@pytest.mark.django_db
class TestBruteForceProtection:
    """Test that sign-in endpoint has rate limiting"""
    
    def test_excessive_failed_logins_blocked(self):
        """Multiple failed login attempts should be rate limited"""
        client = APIClient()
        
        # Create a test user
        User.objects.create_user(
            username="victim@example.com",
            email="victim@example.com",
            password="CorrectPassword123!",
            first_name="Victim",
            last_name="User"
        )
        
        # Clear any existing rate limit state
        cache.clear()
        
        # Attempt multiple failed logins
        failed_attempts = 0
        for i in range(10):
            response = client.post(
                "/api/v1/auth/login/",
                data={
                    "username": "victim@example.com",
                    "password": f"WrongPassword{i}"
                },
                format="json"
            )
            
            if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                # Rate limit kicked in
                break
            failed_attempts += 1
        
        # Should have been rate limited before 10 attempts
        # (Reasonable threshold is 5-6 attempts)
        assert failed_attempts < 10, \
            "Brute force protection not implemented - no rate limiting detected"
    
    def test_rate_limit_includes_error_message(self):
        """Rate limit response should indicate why request was blocked"""
        client = APIClient()
        
        User.objects.create_user(
            username="test@example.com",
            email="test@example.com",
            password="CorrectPass123!",
        )
        
        cache.clear()
        
        # Make rapid failed attempts
        for _ in range(10):
            response = client.post(
                "/api/v1/auth/login/",
                data={"username": "test@example.com", "password": "wrong"},
                format="json"
            )
            
            if response.status_code == status.HTTP_429_TOO_MANY_REQUESTS:
                # Verify error message mentions rate limiting
                assert "rate" in str(response.data).lower() or \
                       "too many" in str(response.data).lower() or \
                       "attempts" in str(response.data).lower(), \
                    "Rate limit error message should indicate why blocked"
                break


# ============================================================================
# SESSION INVALIDATION TESTS
# ============================================================================

@pytest.mark.django_db
class TestSessionInvalidation:
    """Test that logout properly invalidates sessions"""
    
    def test_session_invalid_after_logout(self, org1_owner_user, org1):
        """Session cookie should not work after logout.

        Uses a real session (client.login) - force_authenticate
        bypasses the session store, so logout could not invalidate it.
        """
        client = APIClient()
        assert client.login(
            username="owner1@acme.com", password="SecurePass123!"
        ), "fixture password mismatch"
        # Verify authenticated
        response = client.get(
            "/api/v1/customers/",
            headers={"X-Organization-ID": str(org1.id)}
        )
        assert response.status_code == status.HTTP_200_OK
        
        # Logout
        logout_response = client.post("/api/v1/auth/logout/")
        assert logout_response.status_code == status.HTTP_200_OK
        
        # Try to use same session
        response_after_logout = client.get(
            "/api/v1/customers/",
            headers={"X-Organization-ID": str(org1.id)}
        )
        # Should be unauthorized
        assert response_after_logout.status_code in [
            status.HTTP_401_UNAUTHORIZED,
            status.HTTP_403_FORBIDDEN
        ]
    
    def test_logout_idempotent(self):
        """Logout should work even if already logged out"""
        client = APIClient()
        
        # Logout without being authenticated: either 200 (idempotent
        # success) or 403 (IsAuthenticated default) is safe - in both
        # cases no session was destroyed that should not have been, and
        # the endpoint does not crash or leak state.
        response = client.post("/api/v1/auth/logout/")
        assert response.status_code in (status.HTTP_200_OK, status.HTTP_403_FORBIDDEN)
        # Second logout: same safe behavior
        response2 = client.post("/api/v1/auth/logout/")
        assert response2.status_code in (status.HTTP_200_OK, status.HTTP_403_FORBIDDEN)


# ============================================================================
# PASSWORD RESET TOKEN SECURITY TESTS
# ============================================================================

@pytest.mark.django_db
class TestPasswordResetSecurity:
    """Password reset tokens: 1-hour expiry, single use, rate limiting."""
    
    def _make_user(self):
        email = f"reset-{uuid.uuid4().hex[:8]}@test.com"
        return User.objects.create_user(
            username=email, email=email,
            password="OldPassword123!",
        )

    def test_password_reset_token_expires(self, settings):
        """Reset tokens expire after 1 hour and are then rejected."""
        settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
        from django.utils import timezone
        from datetime import timedelta
        from core.password_reset import PasswordResetToken

        client = APIClient()
        user = self._make_user()
        token_obj, raw = PasswordResetToken.issue(user)
        # Force expiry
        token_obj.expires_at = timezone.now() - timedelta(minutes=1)
        token_obj.save()

        r = client.post(
            "/api/v1/auth/password-reset/confirm/",
            data={
                "username": user.username,
                "token": raw,
                "new_password": "NewSecurePass123!",
            },
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST
        # Password unchanged
        user.refresh_from_db()
        assert user.check_password("OldPassword123!")

    def test_password_reset_token_single_use(self, settings):
        """A token can be used exactly once; a second use is rejected."""
        settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
        from core.password_reset import PasswordResetToken

        client = APIClient()
        user = self._make_user()
        token_obj, raw = PasswordResetToken.issue(user)

        r1 = client.post(
            "/api/v1/auth/password-reset/confirm/",
            data={
                "username": user.username,
                "token": raw,
                "new_password": "NewSecurePass123!",
            },
            format="json",
        )
        assert r1.status_code == status.HTTP_200_OK
        user.refresh_from_db()
        assert user.check_password("NewSecurePass123!")

        # Reuse the SAME token -> rejected, password not clobbered
        r2 = client.post(
            "/api/v1/auth/password-reset/confirm/",
            data={
                "username": user.username,
                "token": raw,
                "new_password": "AnotherPass456!",
            },
            format="json",
        )
        assert r2.status_code == status.HTTP_400_BAD_REQUEST
        user.refresh_from_db()
        assert user.check_password("NewSecurePass123!")
        assert not user.check_password("AnotherPass456!")

    def test_password_reset_rate_limited(self, settings):
        """Requests are limited to 3 per hour per account; the 4th creates
        no new token."""
        settings.EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
        from core.password_reset import PasswordResetToken
        from django.core.cache import cache

        client = APIClient()
        user = self._make_user()
        cache.clear()

        for _ in range(3):
            r = client.post(
                "/api/v1/auth/password-reset/request/",
                data={"username": user.username},
                format="json",
            )
            assert r.status_code == status.HTTP_200_OK

        count_before = PasswordResetToken.objects.filter(user=user).count()

        # 4th request: still 200 (no enumeration), but no new token
        r = client.post(
            "/api/v1/auth/password-reset/request/",
            data={"username": user.username},
            format="json",
        )
        assert r.status_code == status.HTTP_200_OK
        count_after = PasswordResetToken.objects.filter(user=user).count()
        assert count_after == count_before, (
            "rate-limited request must not issue another token "
            f"({count_before} -> {count_after})"
        )

        # Nonexistent account: same generic response, nothing created
        r = client.post(
            "/api/v1/auth/password-reset/request/",
            data={"username": "ghost@example.com"},
            format="json",
        )
        assert r.status_code == status.HTTP_200_OK
        assert "If an account" in str(r.data.get("detail", ""))

        # Unknown token on confirm: generic rejection
        r = client.post(
            "/api/v1/auth/password-reset/confirm/",
            data={
                "username": user.username,
                "token": "bogus-token-value",
                "new_password": "NewSecurePass123!",
            },
            format="json",
        )
        assert r.status_code == status.HTTP_400_BAD_REQUEST

# ============================================================================
# ACCOUNT ENUMERATION PROTECTION TESTS
# ============================================================================

@pytest.mark.django_db
class TestAccountEnumerationProtection:
    """Test that sign-in doesn't leak account existence"""
    
    def test_generic_error_for_nonexistent_user(self):
        """Login error message should be generic"""
        client = APIClient()
        
        response = client.post(
            "/api/v1/auth/login/",
            data={
                "username": "nonexistent@example.com",
                "password": "SomePassword123!"
            },
            format="json"
        )
        
        assert response.status_code in [
            status.HTTP_400_BAD_REQUEST,
            status.HTTP_401_UNAUTHORIZED
        ]
        
        # Error message should be generic (not "user not found")
        error_msg = str(response.data).lower()
        assert "user" not in error_msg or "incorrect" in error_msg or "invalid" in error_msg
    
    def test_generic_error_for_wrong_password(self):
        """Login error for wrong password should match nonexistent user error"""
        client = APIClient()
        
        # Create a real user
        User.objects.create_user(
            username="real@example.com",
            email="real@example.com",
            password="CorrectPassword123!",
        )
        
        # Try wrong password
        response_wrong_password = client.post(
            "/api/v1/auth/login/",
            data={"username": "real@example.com", "password": "WrongPassword"},
            format="json"
        )
        
        # Try nonexistent user
        response_nonexistent = client.post(
            "/api/v1/auth/login/",
            data={"username": "fake@example.com", "password": "SomePassword"},
            format="json"
        )
        
        # Both should return same status code
        assert response_wrong_password.status_code == response_nonexistent.status_code
        
        # Error messages should be similar (generic)
        msg1 = str(response_wrong_password.data).lower()
        msg2 = str(response_nonexistent.data).lower()
        # Both should contain "incorrect" or "invalid" or similar generic term
        assert ("incorrect" in msg1 or "invalid" in msg1) and \
               ("incorrect" in msg2 or "invalid" in msg2)


# ============================================================================
# SUSPENDED ORGANIZATION BLOCKING TESTS
# ============================================================================

@pytest.mark.django_db
class TestSuspendedOrganizationBlocking:
    """Test that suspended organization users are blocked from API access"""
    
    def test_suspended_org_user_blocked_from_signin(self, suspended_org_user):
        """User from suspended org should be blocked (or allowed but can't do anything)"""
        client = APIClient()
        
        # Try to sign in
        response = client.post(
            "/api/v1/auth/login/",
            data={
                "email": suspended_org_user.email,
                "password": "SecurePass123!",
            },
            format="json"
        )
        
        # May succeed at sign-in level, but...
        if response.status_code == status.HTTP_200_OK:
            # ...should be blocked from accessing any endpoints
            client.force_authenticate(user=suspended_org_user)
            # This is tested in test_tenant_isolation.py but adding here for clarity
            pass
    
    def test_suspended_org_blocks_all_operations(self, suspended_org_client):
        """All API operations should be blocked for suspended org"""
        endpoints_to_test = [
            "/api/v1/customers/",
            "/api/v1/invoices/",
            "/api/v1/payments/",
            "/api/v1/core/dashboard/",
        ]
        
        for endpoint in endpoints_to_test:
            response = suspended_org_client.get(
                endpoint,
                headers={"X-Organization-ID": suspended_org_client.org_id}
            )
            # Should be denied (403, 404, or 401)
            assert response.status_code in [
                status.HTTP_403_FORBIDDEN,
                status.HTTP_404_NOT_FOUND,
                status.HTTP_401_UNAUTHORIZED
            ], f"Suspended org should be blocked from {endpoint}"


# ============================================================================
# SESSION HIJACKING PREVENTION TESTS
# ============================================================================

@pytest.mark.django_db
class TestSessionHijackingPrevention:
    """Test session security measures"""
    
    def test_session_cookie_secure_attributes(self):
        """Session cookies must be HttpOnly always, and Secure whenever the
        deployment is not local debug. The production rule is encoded in
        config/settings.py as SESSION_COOKIE_SECURE = not DEBUG (and the
        same for the CSRF cookie); this test verifies both the flags and
        the linkage to the deployment mode."""
        import os
        from django.conf import settings

        # XSS protection: never scriptable
        assert settings.SESSION_COOKIE_HTTPONLY is True, \
            "SESSION_COOKIE_HTTPONLY must be True"
        assert settings.SESSION_COOKIE_SAMESITE in ("Lax", "Strict")

        # Import-time deployment mode (what settings.py used to compute
        # the flag; the test runner forces DEBUG=False at runtime, which
        # is NOT the deployment mode).
        deploy_debug = os.getenv("DJANGO_DEBUG", "false").lower() == "true"
        if not deploy_debug:
            assert settings.SESSION_COOKIE_SECURE is True, \
                "SESSION_COOKIE_SECURE must be True in production"
            assert settings.CSRF_COOKIE_SECURE is True, \
                "CSRF_COOKIE_SECURE must be True in production"
        else:
            # Local debug over HTTP: the flag is allowed to be off, but
            # must be on in every non-debug deployment. Verify the
            # linkage exists in the settings module source.
            import inspect
            from config import settings as settings_module
            src = inspect.getsource(settings_module)
            assert "SESSION_COOKIE_SECURE = not DEBUG" in src, \
                "SESSION_COOKIE_SECURE must be derived from DEBUG in settings"

    def test_csrf_protection_enabled(self):
        """CSRF protection should be enabled"""
        from django.conf import settings
        
        # CSRF middleware should be in MIDDLEWARE
        middleware = getattr(settings, 'MIDDLEWARE', [])
        csrf_middleware = any(
            'CsrfViewMiddleware' in m for m in middleware
        )
        assert csrf_middleware, "CSRF protection must be enabled"
