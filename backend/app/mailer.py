"""Pluggable mailer for the email-verification code (Batch 1 / audit F6).

- Production: Resend (https://api.resend.com/emails) when RESEND_API_KEY
  is set in the environment. The key is never in code and never printed.
- Local dev: the code is appended to backend/dev_outbox.log — the Hisab
  AI pattern (local SMTP was never configured there either). The file is
  gitignored (*.log).

No SMS: sending codes by SMS costs money per message, so email code +
authenticator app is the whole second-factor story.
"""
import json
import os
from datetime import datetime
from .localtime import utcnow_naive

import httpx

from .config import MAIL_DEV_OUTBOX, MAIL_FROM, RESEND_API_KEY

RESEND_URL = "https://api.resend.com/emails"


def _send(email: str, subject: str, text: str, outbox_extra: dict) -> bool:
    """Shared sender: Resend in production, the dev outbox in dev.
    Returns True on success. Never raises — callers log and decide
    (dev mode always succeeds by writing the outbox; a failed Resend
    call in production is a 503)."""
    if RESEND_API_KEY:
        try:
            resp = httpx.post(
                RESEND_URL,
                headers={
                    "Authorization": f"Bearer {RESEND_API_KEY}",
                    "Content-Type": "application/json",
                },
                json={"from": MAIL_FROM, "to": [email],
                      "subject": subject, "text": text},
                timeout=15,
            )
            if resp.status_code in (200, 201):
                return True
            print(f"[mailer] Resend rejected the email: {resp.status_code}")
            return False
        except Exception as exc:  # noqa: BLE001 — mail failure is not fatal
            print(f"[mailer] Resend call failed: {exc}")
            return False
    # Dev mode: write to the local outbox (never print a code or a link
    # to stdout in production logs either — the file is the dev-only
    # channel).
    try:
        os.makedirs(os.path.dirname(MAIL_DEV_OUTBOX) or ".", exist_ok=True)
        row = {"to": email, "subject": subject,
               "sent_at": utcnow_naive().isoformat() + "Z"}
        row.update(outbox_extra)
        with open(MAIL_DEV_OUTBOX, "a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
        return True
    except Exception as exc:  # noqa: BLE001
        print(f"[mailer] dev outbox write failed: {exc}")
        return False


def send_verification_code(email: str, code: str) -> bool:
    """Sends the 6-digit signup code. Returns True on success."""
    subject = "Your Rung verification code"
    text = (
        f"Your Rung verification code is: {code}\n\n"
        "It expires in 15 minutes. If you didn't create this account, "
        "ignore this email."
    )
    return _send(email, subject, text, {"code": code})


def send_set_password(email: str, reset_url: str) -> bool:
    """Sends the set-a-password link for Google-only accounts
    (Batch 12, H3). Same token machinery as a password reset — the
    link expires in 30 minutes and works once — but the copy says
    "set" instead of "reset", because the account never had one."""
    subject = "Set your Rung password"
    text = (
        "You signed in to Rung with Google and asked to set a password "
        "so you can turn on two-factor authentication or delete your "
        "account.\n\n"
        "Set it here (the link expires in 30 minutes and works "
        f"once):\n{reset_url}\n\n"
        "If you didn't ask for this, ignore this email — nothing "
        "changes."
    )
    return _send(email, subject, text, {"reset_url": reset_url})


def send_password_reset(email: str, reset_url: str) -> bool:
    """Sends the password-reset link (Batch 6, N2). Returns True on
    success. Same Resend test-domain caveat as the verification code:
    until a custom domain is live, the mail only delivers to the
    account owner's own address."""
    subject = "Reset your Rung password"
    text = (
        "Someone asked to reset the password for this Rung "
        "account.\n\n"
        "Reset it here (the link expires in 30 minutes and works "
        f"once):\n{reset_url}\n\n"
        "If you didn't ask for this, ignore this email — your "
        "password stays as it is."
    )
    return _send(email, subject, text, {"reset_url": reset_url})
