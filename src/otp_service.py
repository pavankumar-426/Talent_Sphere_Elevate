import os
import secrets
import smtplib
from datetime import datetime, timedelta
from email.message import EmailMessage

from werkzeug.security import check_password_hash, generate_password_hash

from src.database import (
    create_login_otp_record,
    get_latest_login_otp,
    get_login_otp_by_id,
    increment_login_otp_attempts,
    invalidate_user_login_otps,
    mark_login_otp_used,
)


def _env_bool(name, default=False):
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    return raw.strip().lower() in ("1", "true", "yes", "on")


def _env_int(name, default):
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    try:
        return int(raw.strip())
    except ValueError:
        return default


def get_otp_config():
    """Read OTP and SMTP configuration from environment variables."""
    smtp_host = (os.getenv("SMTP_HOST") or "").strip()
    smtp_port = _env_int("SMTP_PORT", 587)
    smtp_username = (
        os.getenv("SMTP_USERNAME")
        or os.getenv("SMTP_USER")
        or os.getenv("EMAIL_USER")
        or ""
    ).strip()
    smtp_password = (
        os.getenv("SMTP_PASSWORD")
        or os.getenv("EMAIL_PASSWORD")
        or ""
    )
    smtp_from = (
        os.getenv("SMTP_FROM_EMAIL")
        or os.getenv("SMTP_FROM")
        or smtp_username
        or "no-reply@talentsphere.local"
    ).strip()
    smtp_use_ssl = _env_bool("SMTP_USE_SSL", default=(smtp_port == 465))
    smtp_use_tls = _env_bool("SMTP_USE_TLS", default=not smtp_use_ssl)
    smtp_timeout = max(3, _env_int("SMTP_TIMEOUT_SECONDS", 15))
    allow_unauth = _env_bool("SMTP_ALLOW_UNAUTHENTICATED", default=False)

    expiry_minutes = max(1, min(30, _env_int("OTP_EXPIRY_MINUTES", 5)))
    resend_cooldown = max(5, min(300, _env_int("OTP_RESEND_COOLDOWN_SECONDS", 30)))
    max_attempts = max(1, min(10, _env_int("OTP_MAX_ATTEMPTS", 5)))
    dev_fallback = _env_bool("OTP_DEV_FALLBACK", default=True)

    smtp_configured = bool(smtp_host and (allow_unauth or (smtp_username and smtp_password)))

    return {
        "smtp_host": smtp_host,
        "smtp_port": smtp_port,
        "smtp_username": smtp_username,
        "smtp_password": smtp_password,
        "smtp_from": smtp_from,
        "smtp_use_ssl": smtp_use_ssl,
        "smtp_use_tls": smtp_use_tls,
        "smtp_timeout": smtp_timeout,
        "smtp_configured": smtp_configured,
        "expiry_minutes": expiry_minutes,
        "resend_cooldown_seconds": resend_cooldown,
        "max_attempts": max_attempts,
        "dev_fallback": dev_fallback,
    }


def mask_email(email):
    """Mask an email address for safe display (e.g., p***@example.com)."""
    clean = (email or "").strip()
    if "@" not in clean:
        return clean
    local, domain = clean.split("@", 1)
    if len(local) <= 1:
        masked_local = "*"
    elif len(local) == 2:
        masked_local = local[0] + "*"
    else:
        masked_local = local[0] + "***" + local[-1]
    return f"{masked_local}@{domain}"


def generate_otp_code():
    """Generate a cryptographically secure 6-digit numeric OTP."""
    return f"{secrets.randbelow(1_000_000):06d}"


def send_otp_email(recipient_email, recipient_name, otp_code, config=None):
    """Send the login OTP email via SMTP, or fallback to console in dev mode."""
    cfg = config or get_otp_config()
    expiry_minutes = cfg["expiry_minutes"]

    if not cfg["smtp_configured"]:
        if not cfg["dev_fallback"]:
            return {
                "delivered": False,
                "error": "Email OTP service is not configured. Please set SMTP settings in .env.",
                "status_code": 503,
            }
        print(
            f"[OTP DEV MODE] Login OTP for {recipient_email}: {otp_code} "
            f"(expires in {expiry_minutes} min). Configure SMTP_* in .env for real email delivery."
        )
        return {
            "delivered": True,
            "delivery_mode": "dev_console",
            "dev_otp": otp_code,
        }

    msg = EmailMessage()
    msg["Subject"] = "Your Talent Sphere Elevate Login Verification Code"
    msg["From"] = cfg["smtp_from"]
    msg["To"] = recipient_email

    display_name = (recipient_name or "User").strip()
    plain_body = (
        f"Hello {display_name},\n\n"
        f"Your one-time verification code (OTP) to sign in to Talent Sphere Elevate is:\n\n"
        f"    {otp_code}\n\n"
        f"This code expires in {expiry_minutes} minutes.\n"
        f"If you did not try to sign in, you can safely ignore this email.\n\n"
        f"Regards,\nTalent Sphere Elevate"
    )
    html_body = f"""\
<!DOCTYPE html>
<html>
<body style="font-family:Segoe UI,Arial,sans-serif;background:#f4f6fb;padding:24px;color:#0f172a;">
  <div style="max-width:480px;margin:0 auto;background:#ffffff;border-radius:14px;padding:28px;border:1px solid #e2e8f0;">
    <h2 style="margin:0 0 8px;color:#1e3a8a;">Talent Sphere Elevate</h2>
    <p style="margin:0 0 18px;font-size:14px;color:#475569;">Hello {display_name},</p>
    <p style="margin:0 0 14px;font-size:14px;color:#334155;">
      Use the one-time verification code below to complete your sign-in:
    </p>
    <div style="background:#eef2ff;border:1px solid #c7d2fe;border-radius:10px;padding:16px;text-align:center;margin:18px 0;">
      <span style="font-size:32px;font-weight:800;letter-spacing:8px;color:#1d4ed8;font-family:monospace;">{otp_code}</span>
    </div>
    <p style="margin:0 0 10px;font-size:13px;color:#64748b;">
      This code is valid for <strong>{expiry_minutes} minutes</strong> and can only be used once.
    </p>
    <p style="margin:0;font-size:12px;color:#94a3b8;">
      If you did not attempt to sign in, please ignore this email and consider changing your password.
    </p>
  </div>
</body>
</html>
"""
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")

    try:
        if cfg["smtp_use_ssl"]:
            with smtplib.SMTP_SSL(
                cfg["smtp_host"],
                cfg["smtp_port"],
                timeout=cfg["smtp_timeout"],
            ) as server:
                if cfg["smtp_username"] and cfg["smtp_password"]:
                    server.login(cfg["smtp_username"], cfg["smtp_password"])
                server.send_message(msg)
        else:
            with smtplib.SMTP(
                cfg["smtp_host"],
                cfg["smtp_port"],
                timeout=cfg["smtp_timeout"],
            ) as server:
                server.ehlo()
                if cfg["smtp_use_tls"]:
                    server.starttls()
                    server.ehlo()
                if cfg["smtp_username"] and cfg["smtp_password"]:
                    server.login(cfg["smtp_username"], cfg["smtp_password"])
                server.send_message(msg)

        return {
            "delivered": True,
            "delivery_mode": "email",
        }
    except Exception as exc:
        print(f"[OTP SMTP ERROR] Failed to send OTP to {recipient_email}: {exc}")
        return {
            "delivered": False,
            "error": "Unable to send verification email right now. Please try again shortly.",
            "status_code": 502,
        }


def issue_login_otp(user_id, email, name, enforce_cooldown=False):
    """Create, store, and deliver a new login OTP for a user."""
    cfg = get_otp_config()
    now = datetime.now()

    if enforce_cooldown:
        latest = get_latest_login_otp(user_id)
        if latest and latest.get("created_at"):
            try:
                created_dt = datetime.fromisoformat(latest["created_at"])
                elapsed = (now - created_dt).total_seconds()
                if elapsed < cfg["resend_cooldown_seconds"]:
                    retry_after = int(cfg["resend_cooldown_seconds"] - elapsed) + 1
                    return {
                        "error": f"Please wait {retry_after} seconds before requesting a new OTP.",
                        "status_code": 429,
                        "retry_after": retry_after,
                    }
            except (ValueError, TypeError):
                pass

    otp_code = generate_otp_code()
    otp_hash = generate_password_hash(otp_code)
    created_at_iso = now.isoformat(timespec="seconds")
    expires_at_iso = (now + timedelta(minutes=cfg["expiry_minutes"])).isoformat(timespec="seconds")

    invalidate_user_login_otps(user_id)
    otp_id = create_login_otp_record(
        user_id=user_id,
        email=email,
        otp_hash=otp_hash,
        created_at=created_at_iso,
        expires_at=expires_at_iso,
    )

    delivery = send_otp_email(email, name, otp_code, config=cfg)
    if not delivery.get("delivered"):
        mark_login_otp_used(otp_id)
        return {
            "error": delivery.get("error", "Unable to send OTP email."),
            "status_code": delivery.get("status_code", 502),
        }

    result = {
        "otp_id": otp_id,
        "masked_email": mask_email(email),
        "expires_in_seconds": cfg["expiry_minutes"] * 60,
        "resend_cooldown_seconds": cfg["resend_cooldown_seconds"],
        "delivery_mode": delivery["delivery_mode"],
    }
    if delivery.get("dev_otp"):
        result["dev_otp"] = delivery["dev_otp"]
    return result


def verify_login_otp(otp_id, user_id, submitted_code):
    """Validate a submitted OTP against its stored hash, expiry, and attempt limit."""
    cfg = get_otp_config()
    code = (submitted_code or "").strip()

    if not code.isdigit() or len(code) != 6:
        return {"error": "Please enter a valid 6-digit OTP code!", "status_code": 400}

    record = get_login_otp_by_id(otp_id)
    if record is None or record["user_id"] != user_id:
        return {"error": "No active OTP request found. Please sign in again.", "status_code": 401}

    if record["used"]:
        return {"error": "This OTP has already been used or invalidated. Please request a new one.", "status_code": 401}

    try:
        expires_dt = datetime.fromisoformat(record["expires_at"])
    except (ValueError, TypeError):
        mark_login_otp_used(otp_id)
        return {"error": "OTP record is invalid. Please sign in again.", "status_code": 401}

    if datetime.now() > expires_dt:
        mark_login_otp_used(otp_id)
        return {"error": "OTP has expired! Please request a new code.", "status_code": 401}

    if record["attempts"] >= cfg["max_attempts"]:
        mark_login_otp_used(otp_id)
        return {
            "error": "Too many incorrect OTP attempts. Please request a new code.",
            "status_code": 429,
        }

    if not check_password_hash(record["otp_hash"], code):
        new_attempts = increment_login_otp_attempts(otp_id)
        remaining = max(0, cfg["max_attempts"] - new_attempts)
        if remaining == 0:
            mark_login_otp_used(otp_id)
            return {
                "error": "Too many incorrect OTP attempts. Please request a new code.",
                "status_code": 429,
            }
        return {
            "error": f"Invalid OTP code. {remaining} attempt(s) remaining.",
            "status_code": 401,
        }

    consumed = mark_login_otp_used(otp_id)
    if not consumed:
        return {"error": "This OTP has already been used. Please sign in again.", "status_code": 401}

    return {"verified": True}
