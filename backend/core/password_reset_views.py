"""Password reset API endpoints (Phase 1 security hardening).

- POST /api/v1/auth/password-reset/request/  {username}
  Always returns 200 with a generic message (no account enumeration).
  Creates a hashed, 1-hour, single-use token when the account exists and
  sends it by email. Rate-limited per account and per IP.

- POST /api/v1/auth/password-reset/confirm/  {username, token, new_password}
  Validates the token (single-use, unexpired), enforces the password
  policy, resets the password, invalidates all of the user's sessions,
  and writes an audit log entry.
"""
from django.contrib.auth import get_user_model, password_validation
from django.contrib.sessions.models import Session
from django.core.cache import cache
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.utils import timezone
from rest_framework import permissions, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.response import Response

from core.models import AuditLog
from .password_reset import (
    PasswordResetToken,
    REQUESTS_PER_ACCOUNT_PER_HOUR,
    REQUESTS_PER_IP_PER_HOUR,
)

User = get_user_model()

GENERIC_RESPONSE = {
    "detail": "If an account with this email exists, a password reset link has been sent."
}


def _client_ip(request):
    xff = request.META.get("HTTP_X_FORWARDED_FOR", "")
    if xff:
        return xff.split(",")[0].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _rate_limited(keys_and_limits):
    """keys_and_limits: [(cache_key, max_per_hour), ...] -> True if any exceeded."""
    exceeded = False
    for key, limit in keys_and_limits:
        try:
            count = int(cache.get(key) or 0)
        except (TypeError, ValueError):
            count = 0
        if count >= limit:
            exceeded = True
            continue
        try:
            cache.incr(key)
        except ValueError:
            cache.set(key, 1, 3600)
    return exceeded


def _delete_user_sessions(user):
    """Delete only this user's active sessions (decoded, not everyone's)."""
    for session in Session.objects.filter(expire_date__gte=timezone.now()):
        data = session.get_decoded()
        if data.get("_auth_user_id") == str(user.id):
            session.delete()


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def password_reset_request(request):
    username = str(request.data.get("username", "")).strip().lower()
    if not username:
        return Response(GENERIC_RESPONSE, status=status.HTTP_200_OK)

    ip = _client_ip(request)
    if _rate_limited([
        (f"pwreset:acct:{username}", REQUESTS_PER_ACCOUNT_PER_HOUR),
        (f"pwreset:ip:{ip}", REQUESTS_PER_IP_PER_HOUR),
    ]):
        # Rate limited: still the generic response, but no token is created.
        return Response(GENERIC_RESPONSE, status=status.HTTP_200_OK)

    user = User.objects.filter(username__iexact=username).first()
    if user is None:
        # Nonexistent account: same generic response, nothing created.
        return Response(GENERIC_RESPONSE, status=status.HTTP_200_OK)

    token, raw = PasswordResetToken.issue(user, ip=ip)

    try:
        send_mail(
            subject="FinPilot AI password reset",
            message=(
                "Use this one-time token to reset your password "
                "(valid for 1 hour):\n\n"
                f"{raw}\n\n"
                "If you did not request this, you can ignore this email."
            ),
            from_email=None,
            recipient_list=[user.email],
            fail_silently=True,
        )
    except Exception:
        pass  # Console backend in dev; never leak SMTP errors

    AuditLog.objects.create(
        actor=user,
        action="auth.password_reset_requested",
        entity_type="user",
        entity_id=str(user.id),
        summary=f"Password reset requested for {user.email}",
    )
    return Response(GENERIC_RESPONSE, status=status.HTTP_200_OK)


@api_view(["POST"])
@permission_classes([permissions.AllowAny])
def password_reset_confirm(request):
    username = str(request.data.get("username", "")).strip().lower()
    raw_token = str(request.data.get("token", "")).strip()
    new_password = str(request.data.get("new_password", ""))

    if not username or not raw_token or not new_password:
        return Response(
            {"detail": "username, token and new_password are required."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    user = User.objects.filter(username__iexact=username).first()
    if user is None:
        return Response(
            {"detail": "Invalid or expired reset token."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    token = PasswordResetToken.consume(raw_token)
    if token is None or token.user_id != user.id:
        # A consumed, expired, or mismatched token.
        return Response(
            {"detail": "Invalid or expired reset token."},
            status=status.HTTP_400_BAD_REQUEST,
        )

    # Enforce the password policy
    try:
        password_validation.validate_password(new_password, user)
    except ValidationError as exc:
        return Response(
            {"detail": " ".join(exc.messages)},
            status=status.HTTP_400_BAD_REQUEST,
        )

    with transaction.atomic():
        user.set_password(new_password)
        user.save(update_fields=["password"])
        _delete_user_sessions(user)
        AuditLog.objects.create(
            actor=user,
            action="auth.password_reset_completed",
            entity_type="user",
            entity_id=str(user.id),
            summary=f"Password reset completed for {user.email}",
        )

    return Response({"detail": "Password has been reset."}, status=status.HTTP_200_OK)
