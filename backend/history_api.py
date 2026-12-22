"""Phase 8: detection history, filtered summaries and CSV / Excel / PDF exports."""
import io, csv
from datetime import datetime, timedelta
from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response, StreamingResponse
from sqlalchemy import func, or_
import auth
from db import Session, Detection, User

router = APIRouter(prefix="/api", tags=["history"])
COLS = [("id", "ID"), ("created", "Time"), ("source", "Source"), ("label", "Object"), ("grp", "Group"), ("material", "Material"),
        ("confidence", "Confidence"), ("location", "Location"), ("user", "User"), ("condition", "Condition"),
        ("contamination", "Contamination"), ("recyclable", "Recyclable"), ("hazardous", "Hazardous"), ("size", "Size"),
        ("quality", "Quality"), ("unknown", "Unknown"), ("track_id", "Track")]


def _day(s, end=False):
    if not s:
        return None
    try:
        d = datetime.strptime(s[:10], "%Y-%m-%d")
    except ValueError:
        raise HTTPException(400, "Dates must be YYYY-MM-DD")
    return d + timedelta(days=1) if end else d


def apply(q, date_from, date_to, user_id, location, source, group, material, unknown, text):
    if date_from: q = q.filter(Detection.created >= _day(date_from))
    if date_to: q = q.filter(Detection.created < _day(date_to, True))
    if user_id: q = q.filter(Detection.user_id == user_id)
    if location: q = q.filter(Detection.location == location)
    if source: q = q.filter(Detection.source == source)
    if group: q = q.filter(Detection.grp == group)
    if material: q = q.filter(Detection.material == material)
    if unknown is not None: q = q.filter(Detection.unknown == unknown)
    if text: q = q.filter(Detection.label.like(f"%{text}%"))
    return q


class F:  # shared query params
    def __init__(self, date_from: str = None, date_to: str = None, user_id: int = None, location: str = None, source: str = None,
                 group: str = None, material: str = None, unknown: bool = None, q: str = None):
        self.a = (date_from, date_to, user_id, location, source, group, material, unknown, q)

    def run(self, db, query):
        return apply(query, *self.a)


def rows_out(db, items):
    names = {u.id: u.name for u in db.query(User)}
    out = []
    for d in items:
        out.append({"id": d.id, "created": d.created.strftime("%Y-%m-%d %H:%M:%S"), "source": d.source, "label": d.label, "grp": d.grp,
                    "material": d.material, "confidence": round(d.confidence or 0, 3), "location": d.location,
                    "user": names.get(d.user_id), "condition": d.condition, "contamination": d.contamination,
                    "recyclable": d.recyclable, "hazardous": d.hazardous, "size": d.size, "quality": d.quality,
                    "unknown": d.unknown, "track_id": d.track_id})
    return out


@router.get("/history")
def history(page: int = 1, size: int = Query(50, le=500), f: F = Depends(), u=Depends(auth.need("history.view"))):
    with Session() as db:
        q = f.run(db, db.query(Detection))
        total = q.count()
        items = q.order_by(Detection.id.desc()).offset((max(1, page) - 1) * size).limit(size).all()
        return {"total": total, "page": page, "size": size, "rows": rows_out(db, items)}


def summary_data(db, f):
    base = lambda *cols: f.run(db, db.query(*cols))
    total = base(func.count(Detection.id)).scalar() or 0
    day = func.date(Detection.created)
    by_day = [(str(d), n) for d, n in base(day, func.count()).group_by(day).order_by(day).all()]
    by_group = dict(base(Detection.grp, func.count()).group_by(Detection.grp).all())
    by_mat = dict(base(Detection.material, func.count()).group_by(Detection.material).all())
    by_loc = {(k or "—"): n for k, n in base(Detection.location, func.count()).group_by(Detection.location).all()}
    names = {x.id: x.name for x in db.query(User)}
    by_user = {names.get(k, "—" if k is None else f"user {k}"): n for k, n in base(Detection.user_id, func.count()).group_by(Detection.user_id).all()}
    return {"total": total, "by_day": by_day, "by_group": by_group, "by_material": by_mat, "by_location": by_loc, "by_user": by_user,
            "avg_confidence": round(base(func.avg(Detection.confidence)).scalar() or 0, 3),
            "unknown": base(func.count(Detection.id)).filter(Detection.unknown == True).scalar() or 0}  # noqa: E712


@router.get("/history/summary")
def summary(f: F = Depends(), u=Depends(auth.need("history.view"))):
    with Session() as db:
        return summary_data(db, f)


@router.get("/history/filters")
def filters(u=Depends(auth.need("history.view"))):
    with Session() as db:
        return {"locations": [x for (x,) in db.query(Detection.location).distinct() if x], "sources": [x for (x,) in db.query(Detection.source).distinct() if x],
                "materials": [x for (x,) in db.query(Detection.material).distinct() if x],
                "users": [{"id": x.id, "name": x.name} for x in db.query(User)]}


@router.get("/reports/export")
def export(format: str = "csv", report: str = "detections", f: F = Depends(), u=Depends(auth.need("reports.export"))):
    if format not in ("csv", "xlsx", "pdf"):
        raise HTTPException(400, "format must be csv, xlsx or pdf")
    if report not in ("detections", "summary"):
        raise HTTPException(400, "report must be detections or summary")
    stamp = datetime.now().strftime("%Y%m%d_%H%M")
    with Session() as db:
        summ = summary_data(db, f)
        cap = {"csv": 200000, "xlsx": 100000, "pdf": 400}[format]
        items = [] if report == "summary" else f.run(db, db.query(Detection)).order_by(Detection.id.desc()).limit(cap).all()
        rows = rows_out(db, items)
    auth.audit("report.export", u, f"{report}.{format}", f"{len(rows)} rows")
    fname = f"waste_{report}_{stamp}.{format}"
    head = {"Content-Disposition": f'attachment; filename="{fname}"'}
    sum_rows = [("Total detections", summ["total"]), ("Avg confidence", summ["avg_confidence"]), ("Unknown items", summ["unknown"])] + \
               [(f"Group: {k}", v) for k, v in summ["by_group"].items()] + [(f"Material: {k}", v) for k, v in summ["by_material"].items()] + \
               [(f"Location: {k}", v) for k, v in summ["by_location"].items()] + [(f"User: {k}", v) for k, v in summ["by_user"].items()] + \
               [(f"Day {k}", v) for k, v in summ["by_day"]]
    if format == "csv":
        buf = io.StringIO()
        w = csv.writer(buf)
        if report == "summary":
            w.writerow(["Metric", "Value"]); w.writerows(sum_rows)
        else:
            w.writerow([h for _, h in COLS]); [w.writerow([r[k] for k, _ in COLS]) for r in rows]
        return Response("\ufeff" + buf.getvalue(), media_type="text/csv; charset=utf-8", headers=head)
    if format == "xlsx":
        from openpyxl import Workbook
        wb = Workbook(write_only=True)
        ws = wb.create_sheet("Summary"); ws.append(["Metric", "Value"]); [ws.append(list(r)) for r in sum_rows]
        if report == "detections":
            ws2 = wb.create_sheet("Detections"); ws2.append([h for _, h in COLS])
            for r in rows:
                ws2.append([("" if r[k] is None else (str(r[k]) if isinstance(r[k], bool) else r[k])) for k, _ in COLS])
        bio = io.BytesIO(); wb.save(bio)
        return Response(bio.getvalue(), media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", headers=head)
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer
    bio = io.BytesIO()
    doc = SimpleDocTemplate(bio, pagesize=landscape(A4), title="Waste report")
    st = getSampleStyleSheet()
    el = [Paragraph("Smart Waste AI - " + ("Summary" if report == "summary" else "Detection") + " report", st["Title"]),
          Paragraph(f"Generated {datetime.now():%Y-%m-%d %H:%M} by {u['name']}", st["Normal"]), Spacer(1, 10)]
    sty = TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#16a34a")), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                      ("GRID", (0, 0), (-1, -1), 0.25, colors.grey), ("FONTSIZE", (0, 0), (-1, -1), 8)])
    t = Table([["Metric", "Value"]] + [[a, str(b)] for a, b in sum_rows[:60]], colWidths=[250, 100]); t.setStyle(sty); el.append(t)
    if rows:
        cols = [("created", "Time"), ("source", "Source"), ("label", "Object"), ("grp", "Group"), ("material", "Material"), ("confidence", "Conf"), ("location", "Location"), ("user", "User")]
        el += [Spacer(1, 14), Paragraph(f"Latest {len(rows)} detections", st["Heading2"])]
        t2 = Table([[h for _, h in cols]] + [[str(r[k] if r[k] is not None else "") for k, _ in cols] for r in rows], repeatRows=1)
        t2.setStyle(sty); el.append(t2)
    doc.build(el)
    return Response(bio.getvalue(), media_type="application/pdf", headers=head)
