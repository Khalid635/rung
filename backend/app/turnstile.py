"""Cloudflare Turnstile CAPTCHA verification (Batch 15).

The three public auth endpoints (register, login, forgot-password) call
verify_turnstile_token BEFORE any DB lookup or Argon2 work, so a bot
cannot burn server resources without passing the challenge first.

Design (spec D2/D3):
- The secret key comes from the environment only (config
  TURNSTILE_SECRET_KEY). Until it is set, verification is OFF and this
  function returns True immediately -- the front door must never 503
  for all users because a key is missing. The off state is loudly
  visible: a startup warning (main.py lifespan) and /health
  turnstile.configured=false.
- A missing/empty token is rejected (False) whenever verification is
  on -- a bot cannot bypass the check by omitting the field.
- Cloudflare unreachable -> TurnstileUnavailable (the endpoint answers
  generic 503). NEVER bypass on upstream errors.
- The secret is never logged; only Cloudflare's error-codes are logged
  (they are not secret).
"""
import httpx

from . import audit, config


class TurnstileUnavailable(Exception):
    """Cloudflare siteverify could not be reached (fail closed)."""


def is_configured() -> bool:
    """True when a secret key is set (verification is on). Read at
    call time so tests can monkeypatch config.TURNSTILE_SECRET_KEY --
    main.py must NOT bind the name at import (the same staleness trap
    as RESEND_API_KEY in health)."""
    return bool(config.TURNSTILE_SECRET_KEY)


def _siteverify(token: str, secret: str, remote_ip: str | None) -> dict:
    """One POST to Cloudflare siteverify. Separated out so tests can
    stub this function without touching the network."""
    payload = {"secret": secret, "response": token}
    if remote_ip:
        payload["remoteip"] = remote_ip
    with httpx.Client(timeout=config.TURNSTILE_TIMEOUT_S) as client:
        resp = client.post(config.TURNSTILE_VERIFY_URL, data=payload)
        resp.raise_for_status()
        return resp.json()


def verify_turnstile_token(token: str | None, remote_ip: str | None) -> bool:
    """True when the token verifies (or verification is off -- see D3).

    Raises TurnstileUnavailable when Cloudflare cannot be reached.
    Returns False for a missing token (when verification is on) or a
    failed validation. The secret is never logged.
    """
    secret = config.TURNSTILE_SECRET_KEY
    if not secret:
        # Batch 15, D3: not configured -- CAPTCHA is OFF. Visible via
        # the startup warning and /health turnstile.configured=false.
        return True
    if not token:
        return False
    try:
        result = _siteverify(token, secret, remote_ip)
    except Exception as exc:  # noqa: BLE001 -- any transport/HTTP error
        audit.log("auth.turnstile_unavailable", detail=type(exc).__name__)
        raise TurnstileUnavailable(str(exc)) from exc
    if result.get("success"):
        return True
    codes = result.get("error-codes") or []
    audit.log("auth.turnstile_failed",
              detail=",".join(str(c) for c in codes) or "unknown")
    return False
