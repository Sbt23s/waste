"""Restore a backup zip made by the Admin > Backup page.
Usage (stop the server first):  cd backend && python restore_backup.py ../data/backups/backup_XXXX.zip [--yes]
WARNING: replaces ALL rows of every table with the backup content."""
import sys, json, zipfile
from datetime import datetime
from sqlalchemy import DateTime, Date

if len(sys.argv) < 2:
    sys.exit(__doc__)
from db import Base, engine  # noqa: E402

z = zipfile.ZipFile(sys.argv[1])
man = json.loads(z.read("manifest.json"))
print("backup from", man["created"], "rows:", sum(man["tables"].values()))
if "--yes" not in sys.argv and input("This DELETES current data. Type yes: ").strip().lower() != "yes":
    sys.exit("aborted")
with engine.begin() as cn:
    for t in reversed(Base.metadata.sorted_tables):
        cn.execute(t.delete())
    for t in Base.metadata.sorted_tables:
        if f"db/{t.name}.json" not in z.namelist():
            continue
        rows = json.loads(z.read(f"db/{t.name}.json"))
        for r in rows:
            for c in t.columns:
                if isinstance(c.type, (DateTime, Date)) and r.get(c.name):
                    r[c.name] = datetime.fromisoformat(r[c.name])
        if rows:
            cn.execute(t.insert(), rows)
        print(" ", t.name, len(rows))
print("restore complete")
