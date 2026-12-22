"""Account management: change own password, admin creates users / resets passwords, login throttling, input checks."""
import re, time
from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel
import auth
from db import Session, User, Role

router = APIRouter(prefix="/api", tags=["account"])
EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]{2,}$")
_fails = {}  # key -> [timestamps of failed logins]
MAX_FAILS, WINDOW = 5, 300


def check_password(pw):
    if len(pw) < 8 or not re.search(r"[A-Za-z]", pw) or not re.search(r"\d", pw):
        raise HTTPException(400, "Password must be at least 8 characters and contain a letter and a number")
    if len(pw) > 128:
        raise HTTPException(400, "Password is too long")


def check_email(e):
    e = (e or "").strip().lower()
    if not EMAIL.match(e) or len(e) > 120:
        raise HTTPException(400, "Please enter a valid email address")
    return e


def throttle_check(*keys):
    now = time.time()
    for k in keys:
        _fails[k] = [t for t in _fails.get(k, []) if now - t < WINDOW]
        if len(_fails[k]) >= MAX_FAILS:
            wait = int(WINDOW - (now - _fails[k][0])) // 60 + 1
            raise HTTPException(429, f"Too many failed attempts. Try again in about {wait} minute(s).")


def throttle_fail(*keys):
    for k in keys:
        _fails.setdefault(k, []).append(time.time())


def throttle_clear(*keys):
    for k in keys:
        _fails.pop(k, None)


class PwChange(BaseModel):
    current: str
    new: str


@router.post("/auth/password")
def change_password(b: PwChange, request: Request, u=Depends(auth.current_user)):
    check_password(b.new)
    with Session() as db:
        x = db.get(User, u["id"])
        if not auth.check_pw(b.current, x.password):
            auth.audit("auth.password_failed", u, ip=request.client and request.client.host)
            raise HTTPException(400, "Your current password is not correct")
        if b.current == b.new:
            raise HTTPException(400, "The new password must be different from the current one")
        x.password = auth.hash_pw(b.new); db.commit()
    auth.audit("auth.password_changed", u, ip=request.client and request.client.host)
    return {"ok": True}


class EmailChange(BaseModel):
    password: str
    email: str


@router.post("/auth/email")
def change_email(b: EmailChange, request: Request, u=Depends(auth.current_user)):
    """Change your own sign-in e-mail (needs the current password). The old address is told about it when SMTP is set up."""
    new = check_email(b.email)
    ip = request.client and request.client.host
    throttle_check("email:" + str(u["id"]))
    with Session() as db:
        x = db.get(User, u["id"])
        if not auth.check_pw(b.password, x.password):
            throttle_fail("email:" + str(u["id"]))
            auth.audit("auth.email_failed", u, ip=ip)
            raise HTTPException(400, "Your password is not correct")
        old = x.email
        if new == old:
            raise HTTPException(400, "That is already your e-mail")
        if db.query(User).filter(User.email == new).first():
            raise HTTPException(400, "That e-mail is already used by another account")
        x.email = new; db.commit()
    auth.audit("auth.email_changed", u, new, f"was {old}", ip=ip)
    try:
        import mailer_api
        if mailer_api.configured():
            mailer_api.send_mail(old, "Your Smart Waste AI sign-in e-mail was changed", f"Your sign-in e-mail was changed from {old} to {new}. If this was not you, contact the administrator.")
    except Exception as e:
        print("[mail] notice failed:", e)
    return {"ok": True, "email": new}


class NewUser(BaseModel):
    name: str
    email: str
    password: str
    role: str = "user"


@router.post("/users")
def create_user(b: NewUser, me=Depends(auth.need("users.manage"))):
    name = b.name.strip()
    if not name or len(name) > 80:
        raise HTTPException(400, "Name is required (max 80 characters)")
    email = check_email(b.email); check_password(b.password)
    with Session() as db:
        role = db.query(Role).filter(Role.name == b.role).first()
        if not role:
            raise HTTPException(400, "Unknown role")
        if role.name == "super_admin" and me["role"] != "super_admin":
            raise HTTPException(403, "Only a super admin can create a super admin")
        if db.query(User).filter(User.email == email).first():
            raise HTTPException(400, "Email already registered")
        db.add(User(name=name, email=email, password=auth.hash_pw(b.password), role_id=role.id)); db.commit()
    auth.audit("user.create", me, email, role.name)
    import app
    return app.users(me)


class Reset(BaseModel):
    password: str


@router.post("/users/{uid}/password")
def reset_password(uid: int, b: Reset, me=Depends(auth.need("users.manage"))):
    check_password(b.password)
    with Session() as db:
        x = db.get(User, uid)
        if not x:
            raise HTTPException(404, "User not found")
        target = db.get(Role, x.role_id)
        if target.name == "super_admin" and me["role"] != "super_admin":
            raise HTTPException(403, "Only a super admin can reset a super admin's password")
        x.password = auth.hash_pw(b.password); db.commit(); email = x.email
    throttle_clear(email)
    auth.audit("user.password_reset", me, email)
    return {"ok": True}
