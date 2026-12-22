"""Phase 2: editable waste categories/rules + app settings (confidence threshold etc.)."""
import json
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
import auth, categories
from db import Session, Setting, WasteCategory
from state import detector

router = APIRouter(prefix="/api", tags=["settings"])

DEFAULTS = {"app_name": "Smart Waste AI", "confidence": 0.25, "unknown_below": 0.35, "default_location": "Main Plant",
            "bin_alert_pct": 80, "classifier_min_conf": 0.5, "allow_registration": True, "show_demo_login": True}
# value limits for numeric settings
LIMITS = {"confidence": (0.01, 0.99), "unknown_below": (0.0, 0.99), "bin_alert_pct": (1, 100), "classifier_min_conf": (0.0, 1.0)}


def get_setting(key, default=None):
    with Session() as db:
        r = db.get(Setting, key)
    if r is None:
        return DEFAULTS.get(key, default)
    try:
        return json.loads(r.value)
    except Exception:
        return r.value


def set_setting(key, value):
    with Session() as db:
        r = db.get(Setting, key)
        if r:
            r.value = json.dumps(value)
        else:
            db.add(Setting(key=key, value=json.dumps(value)))
        db.commit()


def all_settings():
    return {k: get_setting(k) for k in DEFAULTS}


def apply_runtime():
    """Push DB settings/categories into the running detector."""
    detector.conf = float(get_setting("confidence"))
    detector.unknown_below = float(get_setting("unknown_below"))
    load_rules()


def load_rules():
    with Session() as db:
        rows = db.query(WasteCategory).filter(WasteCategory.active == True).order_by(WasteCategory.position, WasteCategory.id).all()  # noqa: E712
        fl = {r.material: (bool(r.recyclable), bool(r.hazardous)) for r in rows}
        rules = [([k.strip().lower() for k in (r.keywords or "").split(",") if k.strip()], r.grp, r.material, r.tip or "") for r in rows]
    categories.set_rules(rules, fl)


def seed_categories():
    with Session() as db:
        if db.query(WasteCategory).count():
            return
        names = {"organic": "Organic / food", "plastic": "Plastic", "metal": "Metal", "paper": "Paper & cardboard",
                 "glass": "Glass", "e-waste": "E-waste", "other": "Other dry waste"}
        for i, (kws, grp, mat, tip) in enumerate(categories.RULES):
            db.add(WasteCategory(name=names.get(mat, mat), keywords=", ".join(kws), grp=grp, material=mat, tip=tip,
                                 recyclable=mat not in ("organic", "other"), hazardous=mat == "e-waste", position=i))
        db.commit()


def cat_dict(r):
    return {"id": r.id, "name": r.name, "keywords": r.keywords, "group": r.grp, "material": r.material, "tip": r.tip,
            "recyclable": bool(r.recyclable), "hazardous": bool(r.hazardous), "active": bool(r.active), "position": r.position}


class Cat(BaseModel):
    name: str
    keywords: str
    group: str
    material: str
    tip: str = ""
    recyclable: bool = True
    hazardous: bool = False
    active: bool = True
    position: int = 0


@router.get("/categories")
def list_categories(u=Depends(auth.need("dashboard.view"))):
    with Session() as db:
        return [cat_dict(r) for r in db.query(WasteCategory).order_by(WasteCategory.position, WasteCategory.id)]


def _check(c: Cat):
    if c.group not in (categories.BIO, categories.DRY):
        raise HTTPException(400, f"group must be '{categories.BIO}' or '{categories.DRY}'")
    if not c.name.strip() or not c.material.strip():
        raise HTTPException(400, "name and material are required")


@router.post("/categories")
def add_category(c: Cat, u=Depends(auth.need("settings.manage"))):
    _check(c)
    with Session() as db:
        r = WasteCategory(name=c.name, keywords=c.keywords, grp=c.group, material=c.material.strip().lower(), tip=c.tip,
                          recyclable=c.recyclable, hazardous=c.hazardous, active=c.active, position=c.position)
        db.add(r); db.commit(); out = cat_dict(r)
    load_rules(); auth.audit("category.create", u, out["id"], c.name)
    return out


@router.put("/categories/{cid}")
def edit_category(cid: int, c: Cat, u=Depends(auth.need("settings.manage"))):
    _check(c)
    with Session() as db:
        r = db.get(WasteCategory, cid)
        if not r:
            raise HTTPException(404)
        r.name, r.keywords, r.grp, r.material, r.tip = c.name, c.keywords, c.group, c.material.strip().lower(), c.tip
        r.recyclable, r.hazardous, r.active, r.position = c.recyclable, c.hazardous, c.active, c.position
        db.commit(); out = cat_dict(r)
    load_rules(); auth.audit("category.update", u, cid, c.name)
    return out


@router.delete("/categories/{cid}")
def del_category(cid: int, u=Depends(auth.need("settings.manage"))):
    with Session() as db:
        db.query(WasteCategory).filter(WasteCategory.id == cid).delete(); db.commit()
    load_rules(); auth.audit("category.delete", u, cid)
    return {"ok": True}


@router.post("/categories/reset")
def reset_categories(u=Depends(auth.need("settings.manage"))):
    with Session() as db:
        db.query(WasteCategory).delete(); db.commit()
    seed_categories(); load_rules(); auth.audit("category.reset", u)
    return list_categories(u)


@router.get("/categories/test")
def test_label(label: str, u=Depends(auth.need("dashboard.view"))):
    """Try how a model label would be classified with the current rules."""
    return categories.map_label(label) or {"group": None, "material": None, "tip": "No rule matches -> ignored"}


@router.get("/settings")
def read_settings(u=Depends(auth.need("dashboard.view"))):
    return all_settings()


@router.put("/settings")
def write_settings(body: dict, u=Depends(auth.need("settings.manage"))):
    clean = {}
    for k, v in body.items():  # validate EVERYTHING first so a bad value never leaves a half-saved state
        if k not in DEFAULTS:
            raise HTTPException(400, f"Unknown setting: {k}")
        if k in LIMITS:
            try:
                v = float(v)
            except Exception:
                raise HTTPException(400, f"{k} must be a number")
            lo, hi = LIMITS[k]
            if not lo <= v <= hi:
                raise HTTPException(400, f"{k} must be between {lo} and {hi}")
        elif isinstance(DEFAULTS[k], bool):
            v = v in (True, 1, "true", "True", "1", "on")
        elif isinstance(DEFAULTS[k], str):
            v = str(v).strip()[:80]
            if k == "app_name" and not v:
                raise HTTPException(400, "App name cannot be empty")
        clean[k] = v
    for k, v in clean.items():
        set_setting(k, v)
    apply_runtime(); auth.audit("settings.update", u, None, json.dumps(clean))
    return all_settings()
