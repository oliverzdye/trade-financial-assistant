"""Schema initialization; source content is populated exclusively by ingestion."""
from .. import database as db
DEMO_UPDATES = []  # compatibility: no sample feed fallback

def load_all():
    db.init_db()
    return {"ok": True, "mode": "real"}
