from datetime import timedelta

import pyotp
from fastapi import APIRouter, Depends, Request, Response
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.errors import AppError
from app.core.ratelimit import login_limiter
from app.core.security import (
    hash_password, hash_token, needs_rehash, new_token, password_problems, verify_password,
)
from app.core.time import utcnow
from app.db import get_db
from app.deps import AuthContext, auth_allow_password_change, client_ip, get_auth
from app.models.user import PasswordResetToken, User
from app.schemas import (
    ChangePasswordIn, ForgotPasswordIn, LoginIn, MeOut, MessageOut, ResetPasswordIn,
    TotpConfirmIn, TotpDisableIn, TotpSetupOut,
)
from app.services import audit
from app.services.mailer import MailNotConfigured, send_mail
from app.services.sessions import (
    clear_session_cookies, create_session, revoke_user_sessions, set_session_cookies,
)

router = APIRouter(prefix="/auth", tags=["auth"])

INVALID = AppError(401, "invalid_credentials", "Onjuist e-mailadres of wachtwoord.")


def me_out(user: User, csrf: str) -> MeOut:
    fields = {f: getattr(user, f) for f in MeOut.model_fields if f != "csrf_token"}
    return MeOut(**fields, csrf_token=csrf)


def _check_password_policy(password: str) -> None:
    problems = password_problems(password)
    if problems:
        raise AppError(422, "weak_password", " ".join(problems))


def _register_failure(db: Session, user: User, ip: str | None, reason: str) -> None:
    s = get_settings()
    user.failed_login_count += 1
    note = reason
    if user.failed_login_count >= s.max_failed_logins:
        user.locked_until = utcnow() + timedelta(minutes=s.lockout_minutes)
        user.failed_login_count = 0
        note = f"{reason}; account tijdelijk geblokkeerd"
    audit.record(db, user_id=user.id, action="login_failed", entity_type="user", entity_id=user.id, ip=ip, note=note)
    db.commit()


@router.post("/login", response_model=MeOut)
def login(data: LoginIn, request: Request, response: Response, db: Session = Depends(get_db)):
    s = get_settings()
    ip = client_ip(request)
    if not login_limiter.hit(f"login:{ip}", s.login_rate_limit_per_minute):
        raise AppError(429, "rate_limited", "Te veel inlogpogingen. Wacht een minuut en probeer het opnieuw.")

    user = db.scalar(select(User).where(User.email == data.email.strip().lower()))
    now = utcnow()
    if user is not None and user.locked_until and user.locked_until > now:
        minutes = max(1, int((user.locked_until - now).total_seconds() // 60) + 1)
        raise AppError(423, "account_locked",
                       f"Account tijdelijk geblokkeerd na te veel mislukte pogingen. Probeer het over {minutes} minuten opnieuw.")

    password_ok = verify_password(user.password_hash if user else None, data.password)
    if user is None or not user.is_active:
        raise INVALID
    if not password_ok:
        _register_failure(db, user, ip, "onjuist wachtwoord")
        raise INVALID

    if user.totp_enabled:
        if not data.totp_code:
            raise AppError(401, "totp_required", "Voer de code uit uw authenticator-app in.")
        if not pyotp.TOTP(user.totp_secret or "").verify(data.totp_code.strip(), valid_window=1):
            _register_failure(db, user, ip, "onjuiste 2FA-code")
            raise AppError(401, "totp_invalid", "De 2FA-code is onjuist.")

    if needs_rehash(user.password_hash):
        user.password_hash = hash_password(data.password)
    user.failed_login_count = 0
    user.locked_until = None
    user.last_login_at = now
    token, sess = create_session(db, user, ip, request.headers.get("user-agent"))
    audit.record(db, user_id=user.id, action="login", entity_type="user", entity_id=user.id, ip=ip)
    db.commit()
    set_session_cookies(response, token, sess.csrf_token)
    return me_out(user, sess.csrf_token)


@router.post("/logout", response_model=MessageOut)
def logout(response: Response, ctx: AuthContext = Depends(auth_allow_password_change), db: Session = Depends(get_db)):
    audit.record(db, user_id=ctx.user.id, action="logout", entity_type="user", entity_id=ctx.user.id, ip=ctx.ip)
    db.delete(db.merge(ctx.session))
    db.commit()
    clear_session_cookies(response)
    return MessageOut(message="U bent uitgelogd.")


@router.get("/me", response_model=MeOut)
def me(ctx: AuthContext = Depends(auth_allow_password_change)):
    return me_out(ctx.user, ctx.session.csrf_token)


@router.post("/change-password", response_model=MessageOut)
def change_password(data: ChangePasswordIn, ctx: AuthContext = Depends(auth_allow_password_change),
                    db: Session = Depends(get_db)):
    user = ctx.user
    if not verify_password(user.password_hash, data.current_password):
        raise AppError(400, "wrong_password", "Het huidige wachtwoord is onjuist.")
    _check_password_policy(data.new_password)
    if verify_password(user.password_hash, data.new_password):
        raise AppError(422, "same_password", "Het nieuwe wachtwoord moet verschillen van het huidige.")
    user.password_hash = hash_password(data.new_password)
    user.must_change_password = False
    revoke_user_sessions(db, user.id, keep=ctx.session)
    audit.record(db, user_id=user.id, action="password_change", entity_type="user", entity_id=user.id, ip=ctx.ip)
    db.commit()
    return MessageOut(message="Uw wachtwoord is gewijzigd.")


@router.post("/forgot-password", response_model=MessageOut)
def forgot_password(data: ForgotPasswordIn, request: Request, db: Session = Depends(get_db)):
    s = get_settings()
    ip = client_ip(request)
    if not login_limiter.hit(f"forgot:{ip}", 5):
        raise AppError(429, "rate_limited", "Te veel verzoeken. Probeer het later opnieuw.")
    if not s.smtp_enabled:
        raise AppError(503, "smtp_disabled",
                       "Wachtwoordherstel per e-mail is niet beschikbaar. Vraag een beheerder om uw wachtwoord te resetten.")
    generic = MessageOut(message="Als dit e-mailadres bekend is, ontvangt u een e-mail met een herstellink.")
    user = db.scalar(select(User).where(User.email == data.email.strip().lower()))
    if user is None or not user.is_active:
        return generic
    token = new_token()
    db.add(PasswordResetToken(user_id=user.id, token_hash=hash_token(token),
                              expires_at=utcnow() + timedelta(minutes=s.password_reset_ttl_minutes)))
    audit.record(db, user_id=user.id, action="password_reset_requested", entity_type="user", entity_id=user.id, ip=ip)
    db.commit()
    link = f"{s.public_url.rstrip('/')}/wachtwoord-herstellen?token={token}"
    body = (
        f"Beste {user.full_name or user.email},\n\n"
        f"Er is gevraagd om uw wachtwoord voor {s.app_name} te herstellen. "
        f"Gebruik deze link binnen {s.password_reset_ttl_minutes} minuten:\n\n{link}\n\n"
        "Heeft u dit niet aangevraagd? Dan kunt u deze e-mail negeren.\n"
    )
    try:
        send_mail(user.email, "Wachtwoord herstellen", body)
    except (MailNotConfigured, OSError):
        raise AppError(502, "mail_failed", "De e-mail kon niet worden verzonden. Probeer het later opnieuw.")
    return generic


@router.post("/reset-password", response_model=MessageOut)
def reset_password(data: ResetPasswordIn, request: Request, db: Session = Depends(get_db)):
    rec = db.scalar(select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(data.token)))
    if rec is None or rec.used_at is not None or rec.expires_at <= utcnow():
        raise AppError(400, "invalid_token", "Deze herstellink is ongeldig of verlopen.")
    _check_password_policy(data.new_password)
    user = db.get(User, rec.user_id)
    assert user is not None
    user.password_hash = hash_password(data.new_password)
    user.must_change_password = False
    user.failed_login_count = 0
    user.locked_until = None
    rec.used_at = utcnow()
    revoke_user_sessions(db, user.id)
    audit.record(db, user_id=user.id, action="password_reset", entity_type="user", entity_id=user.id, ip=client_ip(request))
    db.commit()
    return MessageOut(message="Uw wachtwoord is hersteld. U kunt nu inloggen.")


@router.post("/totp/setup", response_model=TotpSetupOut)
def totp_setup(ctx: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    if ctx.user.totp_enabled:
        raise AppError(409, "totp_already_enabled", "Tweestapsverificatie is al ingeschakeld.")
    secret = pyotp.random_base32()
    ctx.user.totp_secret = secret
    db.commit()
    uri = pyotp.TOTP(secret).provisioning_uri(name=ctx.user.email, issuer_name=get_settings().app_name)
    return TotpSetupOut(secret=secret, otpauth_uri=uri)


@router.post("/totp/confirm", response_model=MessageOut)
def totp_confirm(data: TotpConfirmIn, ctx: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    user = ctx.user
    if not user.totp_secret or not pyotp.TOTP(user.totp_secret).verify(data.code.strip(), valid_window=1):
        raise AppError(400, "totp_invalid", "De code is onjuist. Probeer het opnieuw.")
    user.totp_enabled = True
    audit.record(db, user_id=user.id, action="totp_enable", entity_type="user", entity_id=user.id, ip=ctx.ip)
    db.commit()
    return MessageOut(message="Tweestapsverificatie is ingeschakeld.")


@router.post("/totp/disable", response_model=MessageOut)
def totp_disable(data: TotpDisableIn, ctx: AuthContext = Depends(get_auth), db: Session = Depends(get_db)):
    user = ctx.user
    if not verify_password(user.password_hash, data.password):
        raise AppError(400, "wrong_password", "Het wachtwoord is onjuist.")
    user.totp_enabled = False
    user.totp_secret = None
    audit.record(db, user_id=user.id, action="totp_disable", entity_type="user", entity_id=user.id, ip=ctx.ip)
    db.commit()
    return MessageOut(message="Tweestapsverificatie is uitgeschakeld.")
