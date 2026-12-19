from __future__ import annotations
from collections import defaultdict
from datetime import date, datetime, timedelta
from typing import Iterable
import pandas as pd

def as_date(value):
    try: return date.fromisoformat(str(value)[:10])
    except Exception: return None

def in_range(records, start=None, end=None):
    out = []
    for r in records:
        d = as_date(r.get("record_date"))
        if not d: continue
        if start and d < start: continue
        if end and d > end: continue
        if r.get("status") == "deleted": continue
        out.append(r)
    return out

def completion_stats(records):
    active = [r for r in records if r.get("status") != "deleted"]
    completed = [r for r in active if str(r.get("status","")).lower() in ("completed","done","complete")]
    return {"total": len(active), "completed": len(completed),
            "pending": max(0, len(active)-len(completed)),
            "completion_rate": round(100*len(completed)/len(active),1) if active else None}

def summarize_life(records, start=None, end=None):
    rows = in_range(records, start, end)
    by_type = defaultdict(list)
    for r in rows: by_type[r.get("record_type","unknown")].append(r)
    habit_defs = [r for r in records if r.get("record_type") == "habit_definition" and r.get("status") != "deleted"]
    habit_logs = by_type["habit_attendance"]
    routine_logs = by_type["routine_attendance"]
    tasks = by_type["task"]
    task_completions = by_type["task_completion"]
    study = by_type["study_record"]
    walking = by_type["walking_record"]
    focus = by_type["focus_record"]
    goals = [r for r in records if r.get("record_type") == "goal" and r.get("status") != "deleted"]
    def numeric_sum(items, key="numeric_value"):
        vals=[]
        for x in items:
            try: vals.append(float(x.get(key) or 0))
            except Exception: pass
        return round(sum(vals), 1) if vals else None
    return {
        "period": {"start": start.isoformat() if start else None, "end": end.isoformat() if end else None},
        "records_analysed": len(rows),
        "record_counts": {k: len(v) for k,v in by_type.items()},
        "habits_defined": len(habit_defs), "habit_attendance_entries": len(habit_logs),
        "routine_attendance_entries": len(routine_logs),
        "tasks": completion_stats(tasks),
        "task_completion_entries": len(task_completions),
        "study_minutes": numeric_sum(study, "duration_minutes"),
        "walking_steps": numeric_sum(walking, "numeric_value"),
        "walking_minutes": numeric_sum(walking, "duration_minutes"),
        "focus_minutes": numeric_sum(focus, "duration_minutes"),
        "goals_active": len([g for g in goals if g.get("status") not in ("completed","archived")]),
        "goals_total": len(goals),
        "missing_data_note": "A missing metric means no matching record was entered; it is not treated as zero."
    }

def records_dataframe(records):
    if not records: return pd.DataFrame()
    return pd.DataFrame(records)

def daily_series(records, record_type, metric="duration_minutes", days=30):
    end=date.today(); start=end-timedelta(days=days-1)
    buckets=defaultdict(float)
    seen=False
    for r in in_range(records,start,end):
        if r.get("record_type") != record_type: continue
        d=as_date(r.get("record_date"))
        try: v=float(r.get(metric) or 0)
        except Exception: continue
        buckets[d] += v; seen=True
    if not seen: return pd.DataFrame(columns=["date","value"])
    return pd.DataFrame([{"date":start+timedelta(days=i),"value":buckets[start+timedelta(days=i)]}
                         for i in range(days)])
