"""Login-page branding: image shown beside the login card + headline/tagline.
Public GET endpoints (the login page is shown before anyone signs in); changes need `settings.manage`."""
import os
import cv2
import numpy as np
from fastapi import APIRouter, Depends, File, HTTPException, UploadFile
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
import auth
from config import DATA_DIR
from settings_api import get_setting, set_setting

router = APIRouter(prefix="/api/branding", tags=["branding"])

BRAND_DIR = os.path.join(DATA_DIR, "branding")
CUSTOM = os.path.join(BRAND_DIR, "login.jpg")
DEFAULT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "default_login.png")
MAX_BYTES = 8 * 1024 * 1024
MAX_SIDE = 1920
os.makedirs(BRAND_DIR, exist_ok=True)

DEF_TITLE = "Smart waste management with AI & IoT"
DEF_TAGLINE = "Detect, segregate and track Biodegradable and Dry waste in real time."


def _version():
    p = CUSTOM if os.path.isfile(CUSTOM) else DEFAULT
    return int(os.path.getmtime(p)) if os.path.isfile(p) else 0


_demo = {"at": 0, "val": None}


def _demo_login():
    """Show the default admin login on the sign-in page - but ONLY while that default password still works,
    so it disappears by itself as soon as the admin changes it (and can be switched off in Settings)."""
    if not get_setting("show_demo_login", True):
        return None
    import time
    if time.time() - _demo["at"] < 30:
        return _demo["val"]
    val = None
    try:
        from db import Session, User, Role
        with Session() as db:  # follows the admin's e-mail if it was changed; hidden once the password is no longer the default
            for u in db.query(User).join(Role, User.role_id == Role.id).filter(Role.name == "super_admin", User.active == True).order_by(User.id):  # noqa: E712
                if auth.check_pw("Admin@123", u.password):
                    val = {"email": u.email, "password": "Admin@123"}; break
    except Exception:
        val = None
    _demo.update(at=time.time(), val=val)
    return val


def _info():
    return {"app_name": get_setting("app_name"),
            "title": get_setting("login_title", DEF_TITLE) or DEF_TITLE,
            "tagline": get_setting("login_tagline", DEF_TAGLINE) or DEF_TAGLINE,
            "allow_registration": bool(get_setting("allow_registration", True)),
            "demo_login": _demo_login(),
            "custom_image": os.path.isfile(CUSTOM),
            "image_url": f"/api/branding/image?v={_version()}"}


@router.get("")
def read():
    return _info()


@router.get("/image")
def image():
    p = CUSTOM if os.path.isfile(CUSTOM) else DEFAULT
    if not os.path.isfile(p):
        raise HTTPException(404, "No login image")
    return FileResponse(p, headers={"Cache-Control": "no-cache"})


class Text(BaseModel):
    title: str = Field(max_length=120)
    tagline: str = Field(max_length=240)


@router.put("")
def write_text(b: Text, u=Depends(auth.need("settings.manage"))):
    set_setting("login_title", b.title.strip()[:120])
    set_setting("login_tagline", b.tagline.strip()[:240])
    auth.audit("branding.text", u, None, b.title[:60])
    return _info()


@router.post("/image")
async def upload(file: UploadFile = File(...), u=Depends(auth.need("settings.manage"))):
    data = await file.read(MAX_BYTES + 1)
    if len(data) > MAX_BYTES:
        raise HTTPException(413, "Image is larger than 8 MB")
    img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "That file is not a readable image (use PNG, JPG or WEBP)")
    h, w = img.shape[:2]
    if min(h, w) < 300:
        raise HTTPException(400, "Image is too small (at least 300 px on the short side)")
    if max(h, w) > MAX_SIDE:
        s = MAX_SIDE / max(h, w)
        img = cv2.resize(img, (int(w * s), int(h * s)), interpolation=cv2.INTER_AREA)
    tmp = CUSTOM + ".tmp"
    ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 90])
    if not ok:
        raise HTTPException(500, "Could not save the image")
    with open(tmp, "wb") as f:
        f.write(buf.tobytes())
    os.replace(tmp, CUSTOM)  # atomic: the login page never sees a half-written file
    auth.audit("branding.image", u, None, file.filename)
    return _info()


@router.delete("/image")
def reset_image(u=Depends(auth.need("settings.manage"))):
    if os.path.isfile(CUSTOM):
        os.remove(CUSTOM)
    auth.audit("branding.image.reset", u)
    return _info()
