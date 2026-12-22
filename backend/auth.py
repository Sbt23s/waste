import os, hashlib, hmac, secrets, time
import jwt
from fastapi import Depends, HTTPException, Header, Query
from db import Session, User, Role, Permission, RolePermission

SECRET = os.getenv("JWT_SECRET", "change-me-in-production-" + "waste-ai")
PERMS = ["dashboard.view", "detect.use", "camera.view", "camera.manage", "stats.reset", "users.manage", "roles.manage",
         "settings.manage", "dataset.manage", "training.manage", "models.manage", "tracking.use", "history.view",
         "reports.export", "ops.view", "ops.manage", "iot.manage", "audit.view", "system.admin"]
BASE = ["dashboard.view", "detect.use", "camera.view"]
ROLES = {  # role -> (label, permissions); all editable later in DB
    "super_admin": ("Super Admin", PERMS),
    "admin": ("Admin", [p for p in PERMS if p != "roles.manage"]),
    "ai_engineer": ("AI Engineer", BASE + ["dataset.manage", "training.manage", "models.manage", "tracking.use", "history.view", "settings.manage"]),
    "waste_manager": ("Waste Manager", BASE + ["stats.reset", "history.view", "reports.export", "ops.view", "ops.manage", "tracking.use"]),
    "operator": ("Operator", BASE + ["camera.manage", "tracking.use", "history.view", "ops.view", "iot.manage"]),
    "user": ("User", ["dashboard.view", "detect.use"]),
    "viewer": ("Viewer", ["dashboard.view", "camera.view", "history.view"]),
}


def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(8)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), salt.encode(), 120_000).hex()
    return f"{salt}${h}"


def check_pw(pw, stored):
    salt, _ = stored.split("$")
    return hmac.compare_digest(hash_pw(pw, salt), stored)


def token_for(u):
    return jwt.encode({"sub": str(u.id), "exp": int(time.time()) + 12 * 3600}, SECRET, algorithm="HS256")


def seed():
    with Session() as db:
        if not db.query(Role).count():
            for c in PERMS:
                db.add(Permission(code=c))
            db.flush()
            pm = {p.code: p.id for p in db.query(Permission)}
            rm = {}
            for name, (label, perms) in ROLES.items():
                r = Role(name=name, label=label); db.add(r); db.flush(); rm[name] = r.id
                db.add_all([RolePermission(role_id=r.id, permission_id=pm[c]) for c in perms])
            db.add(User(name="Administrator", email="admin@waste.ai", password=hash_pw("Admin@123"), role_id=rm["super_admin"]))
            db.commit()
        # upgrade path: databases created by an older version get the new permissions (only newly-added ones are granted,
        # so permission changes an admin made earlier are never overwritten)
        have = {p.code: p.id for p in db.query(Permission)}
        roles = {r.name: r.id for r in db.query(Role)}
        for c in PERMS:
            if c in have:
                continue
            p = Permission(code=c); db.add(p); db.flush()
            for name, (_, perms) in ROLES.items():
                if c in perms and name in roles:
                    db.add(RolePermission(role_id=roles[name], permission_id=p.id))
        db.commit()


def user_dict(db, u):
    role = db.get(Role, u.role_id)
    perms = [p.code for p in db.query(Permission).join(RolePermission, RolePermission.permission_id == Permission.id)
             .filter(RolePermission.role_id == u.role_id)]
    return {"id": u.id, "name": u.name, "email": u.email, "role": role.name, "role_label": role.label,
            "permissions": perms, "active": u.active}


def current_user(authorization: str = Header(None), token: str = Query(None)):
    t = token or (authorization or "").replace("Bearer ", "")
    try:
        uid = int(jwt.decode(t, SECRET, algorithms=["HS256"])["sub"])
    except Exception:
        raise HTTPException(401, "Not authenticated")
    with Session() as db:
        u = db.get(User, uid)
        if not u or not u.active:
            raise HTTPException(401, "Account disabled")
        return user_dict(db, u)


def need(perm):
    def dep(u=Depends(current_user)):
        if perm not in u["permissions"]:
            raise HTTPException(403, f"Missing permission: {perm}")
        return u
    return dep


def audit(action, user=None, target=None, detail=None, ip=None):
    """Write an audit-log row. Never raises (auditing must not break the request)."""
    try:
        from db import AuditLog
        with Session() as db:
            db.add(AuditLog(action=action, user_id=user and user.get("id"), user=user and user.get("email"),
                            target=str(target)[:120] if target is not None else None,
                            detail=str(detail)[:500] if detail is not None else None, ip=ip))
            db.commit()
    except Exception as e:
        print("[audit] failed:", e)
