import random
import string
from datetime import datetime, timezone, timedelta

from flask import current_app


def _generate_code(length=6):
    """Generate a random numeric OTP code."""
    return "".join(random.choices(string.digits, k=length))


def can_send_otp(phone: str) -> tuple[bool, str]:
    """
    Check whether an OTP can be sent to the given phone number.
    Returns (True, "") if allowed, (False, reason) if rate-limited.
    """
    from customer_app import db
    from customer_app.models import OTPToken

    max_per_hour = int(current_app.config.get("OTP_MAX_PER_HOUR", 5))
    since = datetime.now(timezone.utc) - timedelta(hours=1)

    count = (
        db.session.query(OTPToken)
        .filter(OTPToken.phone == phone, OTPToken.created_at >= since)
        .count()
    )
    if count >= max_per_hour:
        return False, f"Too many OTP requests. Please wait before requesting again."
    return True, ""


def send_otp(phone: str) -> str:
    """
    Generate a 6-digit OTP, persist it in the database, and send it.
    If SMS_PROVIDER=console (default), prints the OTP to stdout.
    Returns the generated code (useful for testing).
    """
    from customer_app import db
    from customer_app.models import OTPToken

    code = _generate_code()
    token = OTPToken(phone=phone, code=code)
    db.session.add(token)
    db.session.commit()

    provider = current_app.config.get("SMS_PROVIDER", "console").lower()

    if provider == "console":
        print(f"[SMS] OTP for {phone}: {code}", flush=True)
    else:
        # Placeholder for real SMS provider integration (e.g., Twilio, MSG91).
        # Add provider-specific logic here based on SMS_PROVIDER config value.
        print(f"[SMS:{provider}] OTP for {phone}: {code}", flush=True)

    return code


def verify_otp(phone: str, code: str) -> tuple[bool, str]:
    """
    Verify the most recent unused OTP token for the given phone number.

    Checks:
    - Token exists
    - Not expired (within OTP_TTL_SECONDS, default 300)
    - Attempts < 5
    - Code matches

    Increments attempts on each call. Marks token as used on success.

    Returns (True, "") on success, (False, reason) on failure.
    """
    from customer_app import db
    from customer_app.models import OTPToken

    ttl_seconds = int(current_app.config.get("OTP_TTL_SECONDS", 300))
    expiry = datetime.now(timezone.utc) - timedelta(seconds=ttl_seconds)

    token = (
        db.session.query(OTPToken)
        .filter(
            OTPToken.phone == phone,
            OTPToken.used == False,  # noqa: E712
            OTPToken.created_at >= expiry,
        )
        .order_by(OTPToken.created_at.desc())
        .first()
    )

    if token is None:
        return False, "OTP expired or not found. Please request a new one."

    if token.attempts >= 5:
        return False, "Too many incorrect attempts. Please request a new OTP."

    token.attempts += 1
    db.session.flush()

    if token.code != str(code).strip():
        db.session.commit()
        return False, "Invalid OTP. Please try again."

    token.used = True
    db.session.commit()
    return True, ""
