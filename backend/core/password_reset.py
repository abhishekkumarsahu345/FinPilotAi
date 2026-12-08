"""Secure password reset: hashed single-use tokens with 1-hour expiry.

Design notes (Phase 1 security hardening):
- Only the SHA-256 hash of the token is stored; a DB leak does not expose
  usable reset tokens.
- Tokens are single-use (used_at) and expire after 1 hour.
- The request endpoint always returns the same generic response whether
  or not the account exists (no account enumeration).
- Reset requests are rate-limited per account (3/hour) and per IP (10/hour)
  via the cache, and no more than a handful of unused tokens may be
  outstanding per account.
- A successful reset invalidates every active session of the user.
"""
import hashlib
import secrets
import uuid
from datetime import timedelta

from django.conf import settings
from django.db import models
from django.utils import timezone

TOKEN_TTL = timedelta(hours=1)
MAX_ACTIVE_TOKENS = 3
REQUESTS_PER_ACCOUNT_PER_HOUR = 3
REQUESTS_PER_IP_PER_HOUR = 10


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def generate_token() -> str:
    return secrets.token_urlsafe(32)


import uuid as _uuid

class PasswordResetToken(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="password_reset_tokens",
    )
    token_hash = models.CharField(max_length=64, unique=True)
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField()
    used_at = models.DateTimeField(null=True, blank=True)
    requested_ip = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-created_at"]

    # ── Lifecycle helpers ─────────────────────────────────────────────────
    @property
    def is_expired(self):
        return timezone.now() >= self.expires_at

    @property
    def is_used(self):
        return self.used_at is not None

    @property
    def is_valid(self):
        return not self.is_expired and not self.is_used

    # ── Factory ───────────────────────────────────────────────────────────
    @classmethod
    def issue(cls, user, ip=""):
        # Cap outstanding unused tokens per account
        active = cls.objects.filter(user=user, used_at__isnull=True)
        stale_ids = [t.id for t in active if t.is_expired]
        if stale_ids:
            cls.objects.filter(id__in=stale_ids).delete()
        if cls.objects.filter(user=user, used_at__isnull=True).count() >= MAX_ACTIVE_TOKENS:
            cls.objects.filter(user=user, used_at__isnull=True).order_by("created_at").first().delete()
        raw = generate_token()
        return cls.objects.create(
            user=user,
            token_hash=hash_token(raw),
            expires_at=timezone.now() + TOKEN_TTL,
            requested_ip=ip[:64],
        ), raw

    @classmethod
    def consume(cls, raw_token):
        """Return (token, user) for a valid unused, unexpired token, else None."""
        token = (
            cls.objects.select_related("user")
            .filter(token_hash=hash_token(raw_token), used_at__isnull=True)
            .first()
        )
        if token is None or token.is_expired:
            return None
        token.used_at = timezone.now()
        token.save(update_fields=["used_at"])
        return token

    def __str__(self):
        return f"PasswordResetToken for {self.user} (used={self.is_used})"
