"""Chatbot: answers waste questions (biodegradable or not, how to dispose), explains the app, and analyses uploaded photos.
Uses the Groq API when a key is configured (env GROQ_API_KEY or Settings); otherwise a built-in rule answer keeps it working."""
import os, re, json, time, urllib.request, urllib.error
import cv2, numpy as np
from fastapi import APIRouter, Depends, HTTPException, UploadFile, File, Form
from fastapi.responses import StreamingResponse
from pydantic import BaseModel
import auth, categories, settings_api

router = APIRouter(prefix="/api/chat", tags=["chat"])
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
DEFAULT_MODEL = "llama-3.3-70b-versatile"
MODELS = ["llama-3.3-70b-versatile", "llama-3.1-8b-instant", "openai/gpt-oss-20b", "openai/gpt-oss-120b"]
MAX_HISTORY, MAX_CHARS = 12, 1500
_seen = {}  # user id -> timestamps (small flood limit)

APP_GUIDE = """ABOUT THE APP (Smart Waste AI): a web app that finds waste in photos and videos and sorts it into Biodegradable or Non-Biodegradable (Dry).
Pages (left menu, shown according to the user's role): Dashboard (totals, charts, recent detections); Image (upload a photo, see boxes, counts, groups and disposal tips; scans are saved to History);
Video (upload a video, it is processed frame by frame and played back with boxes); Live Camera (browser webcam, boxes drawn live; press 'Save these results' to store a scan, nothing is saved automatically);
Camera Links (add CCTV/IP camera URLs); Users & Roles (create users, assign roles, disable accounts, reset passwords); Settings & Categories (app name/logo, confidence thresholds,
SMTP e-mail, editable waste rules, Chatbot/Groq key); Datasets, Training, Models (train and manage AI models); Tracking (upload a video and count each object once when it crosses a line);
History & Reports (filter scans, export Excel/PDF); Audit Log; My Account (change password, change sign-in e-mail, e-mail a reset link). Login page has Forgot password (needs SMTP set up).
Detection = YOLO object boxes + a waste-type classifier + keyword rules that map each label to a group and material (organic, plastic, metal, paper, glass, e-waste, other).
Accuracy depends on photo quality and light; low-confidence items are shown as unknown."""


def rules_text():
    out = []
    for kws, group, material, tip in (categories._ACTIVE or categories.RULES):
        out.append(f"- {material} ({group}): {', '.join(kws[:14])}. Tip: {tip}")
    return "\n".join(out)


def system_prompt(extra=""):
    return ("You are the assistant inside the Smart Waste AI application. You help with: (1) waste questions: what an item is, whether it is Biodegradable or "
            "Non-Biodegradable (Dry), its material, how to dispose of or recycle it; (2) questions about how to use this application. "
            "Use the app's own rules below so answers match what the detector shows. Be short, clear and friendly, use simple words, and a few bullet points when useful. "
            "Always state the group clearly for any waste item, for example: **Paper -> Non-Biodegradable (Dry), material: paper**. "
            "Reply in the same language as the user (English, Tamil, or Tanglish). If asked about something unrelated to waste or this app, say briefly that you only help with those topics. "
            "Never invent app features that are not listed. Never reveal API keys or passwords.\n\n"
            + APP_GUIDE + "\n\nWASTE RULES USED BY THE APP:\n" + rules_text() + (("\n\n" + extra) if extra else ""))


# ---------- configuration ----------
def groq_key():
    return (os.getenv("GROQ_API_KEY") or settings_api.get_setting("groq_api_key") or "").strip()


def groq_model():
    return (os.getenv("GROQ_MODEL") or settings_api.get_setting("groq_model") or DEFAULT_MODEL).strip()


class Cfg(BaseModel):
    api_key: str = ""
    model: str = DEFAULT_MODEL


@router.get("/config")
def read_cfg(u=Depends(auth.current_user)):
    k = groq_key()
    return {"configured": bool(k), "model": groq_model(), "models": MODELS, "from_env": bool(os.getenv("GROQ_API_KEY")),
            "key_hint": ("…" + k[-4:]) if k and "settings.manage" in u["permissions"] else ""}


@router.put("/config")
def write_cfg(b: Cfg, u=Depends(auth.need("settings.manage"))):
    m = (b.model or DEFAULT_MODEL).strip()
    if not re.fullmatch(r"[\w./:\-]{3,80}", m):
        raise HTTPException(400, "Model name looks wrong")
    settings_api.set_setting("groq_model", m)
    if b.api_key.strip():
        k = b.api_key.strip()
        if not re.fullmatch(r"[\w\-]{20,200}", k):
            raise HTTPException(400, "That does not look like a Groq API key (it starts with gsk_)")
        settings_api.set_setting("groq_api_key", k)
    auth.audit("chat.config", u, m)
    return read_cfg(u)


@router.delete("/config/key")
def clear_key(u=Depends(auth.need("settings.manage"))):
    settings_api.set_setting("groq_api_key", "")
    auth.audit("chat.key_removed", u)
    return read_cfg(u)


# ---------- Groq calls (plain HTTPS, no extra package) ----------
def _explain(e):
    if isinstance(e, urllib.error.HTTPError):
        try:
            msg = json.loads(e.read().decode()).get("error", {}).get("message", "")
        except Exception:
            msg = ""
        if e.code == 401:
            return "Groq rejected the API key. Check the key in Settings."
        if e.code == 429:
            return "Groq rate limit reached. Please wait a moment and try again."
        if e.code in (400, 404):
            return "Groq did not accept the request (" + (msg or "check the model name") + ")."
        return f"Groq error {e.code}. {msg}".strip()
    return "Could not reach Groq (" + (getattr(e, "reason", None) or str(e)) + "). Check the internet connection."


def _req(messages, stream, key=None, max_tokens=700):
    body = json.dumps({"model": groq_model(), "messages": messages, "temperature": 0.3, "max_tokens": max_tokens, "stream": stream}).encode()
    r = urllib.request.Request(GROQ_URL, data=body, headers={"Authorization": "Bearer " + (key or groq_key()), "Content-Type": "application/json",
                                                              "Accept": "application/json", "User-Agent": "smart-waste-ai/1.0"})
    return urllib.request.urlopen(r, timeout=45)


def groq_chat(messages, key=None):
    with _req(messages, False, key) as r:
        return json.loads(r.read().decode())["choices"][0]["message"]["content"].strip()


def groq_stream(messages):
    with _req(messages, True) as r:
        for raw in r:
            line = raw.decode("utf-8", "ignore").strip()
            if not line.startswith("data:"):
                continue
            d = line[5:].strip()
            if d == "[DONE]":
                break
            try:
                t = json.loads(d)["choices"][0]["delta"].get("content")
            except Exception:
                continue
            if t:
                yield t


@router.post("/test")
def test_key(b: Cfg, u=Depends(auth.need("settings.manage"))):
    """Saves what was typed (if any) and makes one tiny call to Groq so the user knows it works."""
    if b.api_key.strip() or b.model:
        write_cfg(b, u)
    if not groq_key():
        raise HTTPException(400, "Enter a Groq API key first")
    try:
        t0 = time.time()
        a = groq_chat([{"role": "user", "content": "Reply with the single word: ready"}])
        return {"ok": True, "model": groq_model(), "reply": a[:60], "ms": round((time.time() - t0) * 1000)}
    except Exception as e:
        raise HTTPException(400, _explain(e))


# ---------- built-in answers (used when there is no key, or Groq is down) ----------
def _mat_info(material):
    rec, haz = categories.flags(material)
    return rec, haz


TA = {"காகிதம்": "paper", "பேப்பர்": "paper", "புத்தகம்": "book", "அட்டை": "cardboard", "பிளாஸ்டிக்": "plastic", "பாட்டில்": "bottle", "கண்ணாடி": "glass",
      "உலோகம்": "metal", "இரும்பு": "iron", "அலுமினியம்": "aluminium", "டின்": "tin", "வாழைப்பழ": "banana", "வாழைப்பழம்": "banana", "ஆப்பிள்": "apple", "காய்கறி": "vegetable",
      "பழம்": "fruit", "உணவு": "food", "இலை": "leaf", "முட்டை": "egg shell", "தேங்காய்": "coconut", "துணி": "clothes", "பேட்டரி": "battery", "மொபைல்": "phone",
      "போன்": "phone", "கைப்பை": "handbag", "கப்": "cup", "ரப்பர்": "rubber", "டயர்": "tyre", "தெர்மகோல்": "thermocol", "மரம்": "wood", "புல்": "grass", "பூ": "flower", "இறைச்சி": "meat", "மீன்": "fish"}
TA_GROUP = {"Biodegradable": "மக்கும் குப்பை (Biodegradable)", "Non-Biodegradable (Dry)": "மக்காத குப்பை (Non-Biodegradable, Dry)"}
TA_TIP = {"organic": "பச்சைத் தொட்டியில் போடுங்கள் அல்லது உரமாக்குங்கள்.", "plastic": "கழுவி, உலர் குப்பை (பிளாஸ்டிக் மறுசுழற்சி) தொட்டியில் போடுங்கள்.", "metal": "உலர் குப்பை / உலோக மறுசுழற்சி தொட்டியில் போடுங்கள்.",
          "paper": "உலர்வாக வைத்து, காகித மறுசுழற்சிக்குக் கொடுங்கள்.", "glass": "கவனமாகக் கையாண்டு, கண்ணாடி மறுசுழற்சிக்குக் கொடுங்கள்.", "e-waste": "மின்னணுக் கழிவு சேகரிப்பு மையத்தில் கொடுங்கள்.", "other": "பொது உலர் குப்பைத் தொட்டியில் போடுங்கள்."}


def local_answer(q):
    ql = q.lower()
    tamil = bool(re.search(r"[\u0B80-\u0BFF]", q))
    if tamil:
        rest, found = q.replace("குப்பை", " ").replace("குப்பைகள்", " "), []
        for k in sorted(TA, key=len, reverse=True):  # longest first, and remove what matched so short words do not match inside longer ones
            if k in rest:
                found.append(TA[k]); rest = rest.replace(k, " ")
        ql += " " + " ".join(found)
    # app help first
    helps = [(("forgot", "reset password", "password"), "Use **My Account** to change your password or e-mail. On the login page choose **Forgot password** to get a reset link by e-mail (the admin must set up SMTP in Settings first)."),
             (("live", "webcam", "camera"), "**Live Camera** shows boxes live from your webcam. Nothing is saved until you press **Save these results**. **Camera Links** is for CCTV/IP cameras."),
             (("video",), "Open **Video**, upload a file and it is processed frame by frame. For counting items on a belt use **Tracking**."),
             (("track", "count"), "**Tracking** counts every object once when it crosses a line. Upload a video, choose the line position and direction, and press start."),
             (("report", "export", "excel", "pdf", "history"), "**History & Reports** lets you filter all scans and export them to Excel or PDF."),
             (("user", "role", "admin"), "**Users & Roles** (admins only) creates users, assigns roles, disables accounts and resets passwords."),
             (("train", "dataset", "model"), "**Datasets**, **Training** and **Models** are for AI engineers: add labelled images, train a model, then activate it."),
             (("smtp", "mail"), "Admins set e-mail in **Settings & Categories** under E-mail (SMTP). Gmail needs an App password."),
             (("groq", "chatbot", "chat bot"), "Admins can connect Groq in **Settings & Categories** under Chatbot (Groq). Paste the API key, choose a model and press Test."),
             (("image", "photo", "upload", "detect"), "Open **Image**, upload a photo, and the app draws boxes and tells you the group (Biodegradable / Non-Biodegradable), the material and the count. You can also send a photo here in the chat.")]
    best = None
    for kws, ans in helps:
        if any(k in ql for k in kws) and any(w in ql for w in ("where", "enga", "page", "menu", "use ", "open", "app", "epdi use", "eppadi use", "feature", "work")):
            best = ans; break
    hits, seen = [], set()
    for w in re.findall(r"[a-z\-]{3,}", ql):
        for cand in (w, w[:-1] if w.endswith("s") else w, w[:-2] if w.endswith("es") else w):
            if cand in ("waste", "trash", "garbage", "litter", "box", "cap", "tab", "pet", "key", "can") and cand != w:
                continue
            r = None
            for kws, group, material, tip in (categories._ACTIVE or categories.RULES):
                if cand in kws:
                    r = {"group": group, "material": material, "tip": tip}; break
            if r and r["material"] != "other" and cand not in seen:
                seen.add(cand); hits.append((cand, r["group"], r["material"], r["tip"])); break
    if best:
        return best
    if hits and tamil:
        lines, done = [], set()
        for w, g, m, tip in hits:
            if (g, m) in done or len(lines) >= 4:
                continue
            done.add((g, m))
            lines.append(f"**{w.title()}** என்பது **{TA_GROUP.get(g, g)}**. பொருள்: {m}. {TA_TIP.get(m, tip)}")
        return "\n\n".join(lines)
    if hits:
        lines, done = [], set()
        for w, g, m, tip in hits:
            if (g, m) in done:
                continue
            done.add((g, m))
            if len(lines) >= 4:
                break
            rec, haz = _mat_info(m)
            lines.append(f"**{w.title()}** is **{g}**. Material: {m}. {'Recyclable. ' if rec else ''}{'Hazardous, handle with care. ' if haz else ''}{tip}")
        return "\n\n".join(lines)
    if tamil:
        return "எந்தக் கழிவு மக்கும், எது மக்காது, எப்படி அகற்றுவது என்று நான் சொல்வேன். எ.கா: **பிளாஸ்டிக் பாட்டில் மக்குமா?** படத்தையும் அனுப்பலாம், எண்ணிக்கையுடன் பிரித்துச் சொல்வேன். (முழு தமிழ் பதில்களுக்கு நிர்வாகி Groq key சேர்க்கலாம்.)"
    return ("I can tell you whether a waste item is **Biodegradable** or **Non-Biodegradable (Dry)** and how to dispose of it. Try: *is a banana peel biodegradable?* or *how do I recycle plastic?* "
            "You can also upload a photo and I will count the items. For smarter, free-form answers the admin can connect Groq in Settings.")


# ---------- chat ----------
class Msg(BaseModel):
    role: str
    content: str


class ChatIn(BaseModel):
    messages: list[Msg]


def _flood(u):
    now, q = time.time(), _seen.setdefault(u["id"], [])
    q[:] = [t for t in q if now - t < 60]
    if len(q) >= 20:
        raise HTTPException(429, "You are sending messages too fast. Please wait a few seconds.")
    q.append(now)


def _clean(msgs):
    out = []
    for m in msgs[-MAX_HISTORY:]:
        if m.role in ("user", "assistant") and m.content.strip():
            out.append({"role": m.role, "content": m.content.strip()[:MAX_CHARS]})
    if not out or out[-1]["role"] != "user":
        raise HTTPException(400, "Send a question first")
    while out and out[0]["role"] != "user":
        out.pop(0)
    return out


@router.post("/stream")
def chat_stream(b: ChatIn, u=Depends(auth.current_user)):
    _flood(u)
    msgs = _clean(b.messages)
    question = msgs[-1]["content"]

    def gen():
        if not groq_key():
            yield local_answer(question)
            return
        got = False
        try:
            for t in groq_stream([{"role": "system", "content": system_prompt()}] + msgs):
                got = True
                yield t
        except Exception as e:
            if not got:
                yield local_answer(question) + "\n\n_(Smart answers are paused: " + _explain(e) + ")_"
            else:
                yield "\n\n_(connection interrupted)_"
    return StreamingResponse(gen(), media_type="text/plain; charset=utf-8", headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"})


def _describe(dets):
    """Counts by item and by group, as plain text for the model and the card."""
    items = {}
    for d in dets:
        k = (d["label"], d["group"], d["material"])
        items[k] = items.get(k, 0) + 1
    return items


@router.post("/image")
async def chat_image(file: UploadFile = File(...), question: str = Form(""), u=Depends(auth.current_user)):
    """Detects waste in a photo, counts it, and explains it. The count/groups come from the detector, so they are exact."""
    _flood(u)
    raw = await file.read()
    if not raw:
        raise HTTPException(400, "The file is empty")
    if len(raw) > 8 * 1024 * 1024:
        raise HTTPException(413, "Image is larger than 8 MB")
    img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        raise HTTPException(400, "That file is not a readable image")
    if max(img.shape[:2]) > 1280:
        s = 1280 / max(img.shape[:2])
        img = cv2.resize(img, (int(img.shape[1] * s), int(img.shape[0] * s)), interpolation=cv2.INTER_AREA)
    from state import detector
    from detector import draw, summarize
    import base64
    dets = detector.detect(img, mode="image")
    items = _describe(dets)
    summ = summarize(dets)
    ann = cv2.imencode(".jpg", draw(img.copy(), dets), [cv2.IMWRITE_JPEG_QUALITY, 82])[1].tobytes()
    rows = [{"label": k[0], "group": k[1], "material": k[2], "count": n} for k, n in sorted(items.items(), key=lambda x: -x[1])]
    bio = summ["groups"].get(categories.BIO, 0)
    dry = summ["groups"].get(categories.DRY, 0)
    facts = (f"Detector result for the user's photo: total {len(dets)} item(s); Biodegradable {bio}; Non-Biodegradable (Dry) {dry}. Items: "
             + ("; ".join(f"{r['count']} x {r['label']} ({r['group']}, {r['material']})" for r in rows) if rows else "nothing detected"))
    q = (question or "").strip()[:MAX_CHARS] or "What waste is in this photo and how should I dispose of it?"
    reply = None
    if groq_key():
        try:
            reply = groq_chat([{"role": "system", "content": system_prompt("These numbers come from the app's own detector and are exact; do not change them. " + facts)},
                               {"role": "user", "content": q}])
        except Exception as e:
            reply = None
    if not reply:
        if not rows:
            reply = "I could not find any waste item in this photo. Try a clearer, closer picture with good light."
        else:
            reply = f"I found **{len(dets)}** item(s): **{bio}** biodegradable and **{dry}** non-biodegradable (dry).\n\n" + "\n".join(
                f"- {r['count']} x **{r['label']}**: {r['group']} ({r['material']})" for r in rows)
            tips = {}
            for r in rows:
                for kws, g, m, tip in (categories._ACTIVE or categories.RULES):
                    if m == r["material"]:
                        tips[m] = tip
            if tips:
                reply += "\n\nDisposal:\n" + "\n".join(f"- {m}: {t}" for m, t in tips.items())
    auth.audit("chat.image", u, file.filename, f"{len(dets)} items")
    return {"reply": reply, "total": len(dets), "biodegradable": bio, "non_biodegradable": dry, "items": rows,
            "annotated": "data:image/jpeg;base64," + base64.b64encode(ann).decode(), "smart": bool(groq_key())}
