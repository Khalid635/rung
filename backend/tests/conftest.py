"""Shared test fixtures.

Batch 16: Turnstile verification is OFF by default in tests. backend/.env
on a developer machine may carry a TURNSTILE_SECRET_KEY (Batch 15 put the
public Cloudflare test key there), and app/config.py load_dotenv()s it at
import — which turns CAPTCHA verification ON for the whole suite and makes
every token-less login/register/forgot-password test fail with 400
"Verification failed". Tests must not depend on a developer's .env: the
Turnstile tests (test_batch15) opt back in per-test.
"""
import pytest

import app.config as config


@pytest.fixture(autouse=True)
def _turnstile_off_by_default(monkeypatch):
    monkeypatch.setattr(config, "TURNSTILE_SECRET_KEY", "")
