from __future__ import annotations
import json, os
from pathlib import Path

def pending_path():
    return Path(os.getenv("LIFE_GAME_STORAGE_DIR","data/uploads")) / "life_game_v4_pending.json"

def save_pending(pending_records, pending_configs):
    path=pending_path()
    path.parent.mkdir(parents=True,exist_ok=True)
    payload={"pending_records":pending_records,"pending_configs":pending_configs}
    tmp=path.with_suffix(".tmp")
    tmp.write_text(json.dumps(payload,ensure_ascii=False,default=str),encoding="utf-8")
    tmp.replace(path)
    return str(path)

def load_pending():
    path=pending_path()
    if not path.exists(): return {"pending_records":{},"pending_configs":{}}
    try:
        data=json.loads(path.read_text(encoding="utf-8"))
        return {"pending_records":data.get("pending_records",{}),"pending_configs":data.get("pending_configs",{})}
    except Exception:
        return {"pending_records":{},"pending_configs":{}}

def clear_pending():
    path=pending_path()
    try: path.unlink()
    except FileNotFoundError: pass
