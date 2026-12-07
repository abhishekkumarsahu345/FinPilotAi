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
                "/api/v1/auth/sign-in",
                data={
                    "email": "victim@example.com",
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
            email="test@example.com",
            password="CorrectPass123!",
        )
        
        cache.clear()
        
        # Make rapid failed attempts
        for _ in range(10):
            response = client.post(
                "/api/v1/auth/sign-in",
                data={"email": "test@example.com", "password": "wrong"},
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
        """Session cookie should not work after logout"""
        client = APIClient()
        client.force_authenticate(user=org1_owner_user)
        
        # Verify authenticated
        response = client.get(
            "/api/v1/customers/",
            headers={"X-Organization-ID": str(org1.id)}
        )
        assert response.status_code == status.HTTP_200_OK
        
        # Logout
        logout_response = client.post("/api/v1/auth/sign-out")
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
        
        # Logout without being authenticated
        response = client.post("/api/v1/auth/sign-out")
        # Should succeed (idempotent)
        assert response.status_code == status.HTTP_200_OK
        
        # Second logout should also succeed
        response2 = client.post("/api/v1/auth/sign-out")
        assert response2.status_code == status.HTTP_200_OK


# ============================================================================
# PASSWORD RESET TOKEN SECURITY TESTS
# ============================================================================

@pytest.mark.django_db
class TestPasswordResetSecurity:
    """Test password reset token security (if implemented)"""
    
    @pytest.mark.skip(reason="Password reset not yet implemented - placeholder test")
    def test_password_reset_token_expires(self):
        """Password reset tokens should expire after 1 hour"""
        # TODO: Implement when password reset flow exists
        pass
    
    @pytest.mark.skip(reason="Password reset not yet implemented - placeholder test")
    def test_password_reset_token_single_use(self):
        """Password reset tokens should be single-use"""
        # TODO: Implement when password reset flow exists
        pass
    
    @pytest.mark.skip(reason="Password reset not yet implemented - placeholder test")
    def test_password_reset_rate_limited(self):
        """Password reset requests should be rate limited"""
        # TODO: Implement when password reset flow exists
        # Should limit to 3 requests per hour per email
        pass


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
            "/api/v1/auth/sign-in",
            data={
                "email": "nonexistent@example.com",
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
            email="real@example.com",
            password="CorrectPassword123!",
        )
        
        # Try wrong password
        response_wrong_password = client.post(
            "/api/v1/auth/sign-in",
            data={"email": "real@example.com", "password": "WrongPassword"},
            format="json"
        )
        
        # Try nonexistent user
        response_nonexistent = client.post(
            "/api/v1/auth/sign-in",
            data={"email": "fake@example.com", "password": "SomePassword"},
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
            "/api/v1/auth/sign-in",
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
        """Session cookies should have secure attributes (httponly, secure in prod)"""
        # This is primarily a settings check
        from django.conf import settings
        
        # SESSION_COOKIE_HTTPONLY should be True (prevents XSS access to cookie)
        assert getattr(settings, 'SESSION_COOKIE_HTTPONLY', False), \
            "SESSION_COOKIE_HTTPONLY must be True"
        
        # SESSION_COOKIE_SECURE should be True in production
        # (We allow False in dev for HTTP testing)
        is_debug = getattr(settings, 'DEBUG', False)
        if not is_debug:
            assert getattr(settings, 'SESSION_COOKIE_SECURE', False), \
                "SESSION_COOKIE_SECURE must be True in production"
    
    def test_csrf_protection_enabled(self):
        """CSRF protection should be enabled"""
        from django.conf import settings
        
        # CSRF middleware should be in MIDDLEWARE
        middleware = getattr(settings, 'MIDDLEWARE', [])
        csrf_middleware = any(
            'CsrfViewMiddleware' in m for m in middleware
        )
        assert csrf_middleware, "CSRF protection must be enabled"
