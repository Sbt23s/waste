"""Small helpers shared by modules without importing app.py (avoids circular imports)."""
from db import Session, Detection


def record_rows(source, dets, user=None, location=None, run_id=None):
    with Session() as db:
        db.add_all([Detection(source=source, label=d["label"], grp=d["group"], material=d["material"], confidence=d["confidence"],
                              user_id=user and user["id"], location=location, plastic_type=d.get("plastic_type"),
                              paper_type=d.get("paper_type"), condition=d.get("condition"), contamination=d.get("contamination"),
                              recyclable=d.get("recyclable"), hazardous=d.get("hazardous"), size=d.get("size"),
                              quality=d.get("quality"), unknown=d.get("unknown"), track_id=d.get("track_id"), run_id=run_id)
                    for d in dets])
        db.commit()
