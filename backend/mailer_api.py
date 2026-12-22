"""SMTP e-mail: settings, test e-mail and the forgot-password flow (e-mailed single-use reset link)."""
import os, ssl, time, hashlib, smtplib
from email.message import EmailMessage
from email.utils import formataddr
import jwt
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
import auth, settings_api, account_api
from db import Session, User

router = APIRouter(prefix="/api", tags=["mail"])
KEYS = ("host", "port", "user", "from_addr", "security")  # stored as settings smtp_<key>; the password is stored as smtp_password and never returned
RESET_MINUTES = 30
_asked = {}  # email -> timestamps of reset requests (limits e-mail spam)


def config():
    """Environment variables (SMTP_HOST, SMTP_PORT, SMTP_USER, SMTP_PASSWORD, SMTP_FROM, SMTP_SECURITY) win over the saved settings."""
    g = lambda k: os.getenv("SMTP_" + k.upper()) or settings_api.get_setting("smtp_" + k) or ""
    c = {"host": g("host").strip(), "port": int(g("port") or 587), "user": g("user").strip(), "password": os.getenv("SMTP_PASSWORD") or settings_api.get_setting("smtp_password") or "",
         "from_addr": (os.getenv("SMTP_FROM") or settings_api.get_setting("smtp_from_addr") or "").strip(), "security": (g("security") or "starttls").lower()}
    c["from_addr"] = c["from_addr"] or c["user"]
    return c


def configured():
    c = config()
    return bool(c["host"] and c["from_addr"])


def send_mail(to, subject, text, html=None):
    c = config()
    if not (c["host"] and c["from_addr"]):
        raise RuntimeError("E-mail (SMTP) is not set up yet")
    m = EmailMessage()
    m["Subject"], m["To"] = subject, to
    m["From"] = formataddr((settings_api.get_setting("app_name") or "Smart Waste AI", c["from_addr"]))
    m.set_content(text)
    if html:
        m.add_alternative(html, subtype="html")
    ctx = ssl.create_default_context()
    if c["security"] == "ssl":
        s = smtplib.SMTP_SSL(c["host"], c["port"], timeout=20, context=ctx)
    else:
        s = smtplib.SMTP(c["host"], c["port"], timeout=20)
        s.ehlo()
        if c["security"] == "starttls":
            s.starttls(context=ctx); s.ehlo()
    try:
        if c["user"] and c["password"]:
            s.login(c["user"], c["password"])
        s.send_message(m)
    finally:
        try:
            s.quit()
        except Exception:
            pass


def _explain(e):
    if isinstance(e, smtplib.SMTPAuthenticationError):
        return "The mail server rejected the user name or password. For Gmail use an App password (needs 2-step verification), not your normal password."
    if isinstance(e, (smtplib.SMTPConnectError, ConnectionError, TimeoutError, OSError)):
        return f"Could not connect to the mail server ({e}). Check host, port and security."
    return f"Sending failed: {e}"


# ---------------- settings ----------------
class Smtp(BaseModel):
    host: str = ""
    port: int = 587
    user: str = ""
    password: str = ""  # empty = keep the saved password
    from_addr: str = ""
    security: str = "starttls"


@router.get("/smtp")
def read_smtp(u=Depends(auth.need("settings.manage"))):
    c = config()
    c["password_set"] = bool(c.pop("password"))
    c["from_env"] = bool(os.getenv("SMTP_HOST"))
    return c


@router.put("/smtp")
def write_smtp(b: Smtp, u=Depends(auth.need("settings.manage"))):
    if b.security not in ("starttls", "ssl", "none"):
        raise HTTPException(400, "Security must be starttls, ssl or none")
    if not 1 <= b.port <= 65535:
        raise HTTPException(400, "Port must be 1-65535")
    for k in KEYS:
        v = getattr(b, k)
        settings_api.set_setting("smtp_" + k, v.strip() if isinstance(v, str) else v)
    if b.password:
        settings_api.set_setting("smtp_password", b.password)
    auth.audit("smtp.update", u, b.host)
    return read_smtp(u)


class Test(BaseModel):
    to: str


@router.post("/smtp/test")
def test_smtp(b: Test, u=Depends(auth.need("settings.manage"))):
    to = account_api.check_email(b.to)
    try:
        send_mail(to, "Smart Waste AI - test e-mail", "Your SMTP settings work. Password reset e-mails will be sent from this address.",
                  "<p>✅ <b>Your SMTP settings work.</b></p><p>Password reset e-mails will be sent from this address.</p>")
    except Exception as e:
        raise HTTPException(400, _explain(e))
    auth.audit("smtp.test", u, to)
    return {"ok": True, "sent_to": to}


# ---------------- forgot / reset password ----------------
def _fingerprint(stored):
    return hashlib.sha256(stored.encode()).hexdigest()[:16]  # changes as soon as the password changes -> link works once


def _origin(request: Request):
    o = request.headers.get("origin")
    if o:
        return o.rstrip("/")
    proto = request.headers.get("x-forwarded-proto") or request.url.scheme
    host = request.headers.get("x-forwarded-host") or request.headers.get("host") or request.url.netloc
    return f"{proto}://{host}"


class Forgot(BaseModel):
    email: str


@router.post("/auth/forgot")
def forgot(b: Forgot, request: Request):
    email = account_api.check_email(b.email)
    if not configured():
        raise HTTPException(503, "E-mail is not set up on this server. Ask the administrator to reset your password.")
    now = time.time()
    _asked[email] = [t for t in _asked.get(email, []) if now - t < 600]
    if len(_asked[email]) >= 3:
        raise HTTPException(429, "Too many requests. Please wait a few minutes and try again.")
    _asked[email].append(now)
    with Session() as db:
        x = db.query(User).filter(User.email == email).first()
        ok = bool(x and x.active)
        if ok:
            tok = jwt.encode({"sub": str(x.id), "purpose": "reset", "fp": _fingerprint(x.password), "exp": int(now) + RESET_MINUTES * 60}, auth.SECRET, algorithm="HS256")
            name = x.name
    if ok:  # same answer whether or not the account exists, so nobody can probe for registered e-mails
        link = f"{_origin(request)}/?reset={tok}"
        try:
            send_mail(email, "Reset your Smart Waste AI password",
                      f"Hi {name},\n\nUse this link to choose a new password (valid {RESET_MINUTES} minutes, works once):\n{link}\n\nIf you did not ask for this, ignore this e-mail.",
                      f"<p>Hi {name},</p><p><a href=\"{link}\" style=\"background:#16a34a;color:#fff;padding:10px 18px;border-radius:8px;text-decoration:none\">Choose a new password</a></p>"
                      f"<p>The link is valid for {RESET_MINUTES} minutes and works once.</p><p style=\"color:#666\">If you did not ask for this, ignore this e-mail.</p>")
        except Exception as e:
            raise HTTPException(502, _explain(e))
        auth.audit("auth.forgot", {"id": None, "email": email}, email)
    return {"ok": True}


class Reset(BaseModel):
    token: str
    password: str


@router.post("/auth/reset")
def reset(b: Reset, request: Request):
    try:
        p = jwt.decode(b.token, auth.SECRET, algorithms=["HS256"])
        if p.get("purpose") != "reset":
            raise ValueError
    except Exception:
        raise HTTPException(400, "This reset link is invalid or has expired. Request a new one.")
    account_api.check_password(b.password)
    with Session() as db:
        x = db.get(User, int(p["sub"]))
        if not x or not x.active or _fingerprint(x.password) != p["fp"]:
            raise HTTPException(400, "This reset link was already used or has expired. Request a new one.")
        x.password = auth.hash_pw(b.password); db.commit(); email = x.email
    account_api.throttle_clear(email)
    auth.audit("auth.password_reset_by_email", {"id": None, "email": email}, email, ip=request.client and request.client.host)
    return {"ok": True}
