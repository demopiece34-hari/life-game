from __future__ import annotations
import streamlit as st
from services.record_service import make_record, queue_record, archive_record, list_records, parse_json
from utils.validation import validate_record, parse_custom_json

def record_form(ctx, record_type, title, fields=None, submit_label="Save entry", default_category=None):
    fields=list(fields or [])
    configured=(ctx.get("settings",{}).get("custom_fields",{}) or {}).get(record_type,[])
    existing_keys={f[0] for f in fields if f}
    for custom in configured if isinstance(configured,list) else []:
        if not isinstance(custom,dict): continue
        key=str(custom.get("key","")).strip()
        if key and key not in existing_keys:
            kind=str(custom.get("type","text")).lower()
            if kind not in ("number","text","textarea","select","checkbox"): kind="text"
            fields.append((key,str(custom.get("label",key)),kind,*([custom.get("options",["Option 1","Option 2"])] if kind=="select" else [])))
    with st.form(f"form_{record_type}_{title}"):
        record_title=st.text_input("Title", placeholder="Enter a short title")
        record_date=st.date_input("Date")
        category_options=ctx["settings"].get("categories",["Personal"]) or ["Other"]
        category=st.selectbox("Category", category_options)
        values={}
        for field in fields:
            key,label,kind,*opts=field
            if kind=="number": values[key]=st.number_input(label,min_value=0.0,value=0.0,step=float(opts[0] if opts else 1.0))
            elif kind=="text": values[key]=st.text_input(label)
            elif kind=="textarea": values[key]=st.text_area(label)
            elif kind=="select": values[key]=st.selectbox(label,opts[0])
            elif kind=="time": values[key]=st.time_input(label)
            elif kind=="checkbox": values[key]=st.checkbox(label)
            elif kind=="multiselect": values[key]=st.multiselect(label,opts[0])
        custom=st.text_area("Custom details (JSON object)", value="{}", help="Optional flexible fields.")
        submitted=st.form_submit_button(submit_label,use_container_width=True)
    if submitted:
        if not record_title.strip():
            st.error("Please enter a title.")
            return
        try: details=parse_custom_json(custom)
        except ValueError as exc:
            st.error(str(exc)); return
        details.update({k:v.isoformat() if hasattr(v,"isoformat") else v for k,v in values.items()})
        record=make_record(record_type,record_title,record_date=record_date.isoformat(),
                           category=category,details=details)
        # Lift commonly analysed fields to top-level columns.
        for key in ("duration_minutes","numeric_value","unit","target_value","start_time","end_time","status","notes_text"):
            if key in details: record[key]=details[key]
        try: validate_record(record); queue_record(ctx,record)
        except ValueError as exc: st.error(str(exc)); return
        st.success("Entry added to local cache. Use SYNC CHANGES to save it to Google Sheets.")

def render_record_list(ctx, record_type, title=None, editable=True):
    include_archived=st.checkbox("Show archived / deleted entries",value=False,key=f"show_archived_{record_type}")
    rows=list_records(ctx,record_type,include_archived=include_archived)
    st.subheader(title or record_type.replace("_"," ").title())
    if not rows:
        st.info("No entries recorded yet.")
        return
    import pandas as pd
    df=pd.DataFrame([{"Date":r.get("record_date"),"Title":r.get("title"),"Category":r.get("category"),
                      "Status":r.get("status"),"Value":r.get("numeric_value"),
                      "Duration (min)":r.get("duration_minutes"),"Notes":r.get("notes_text","")[:80],
                      "record_id":r.get("record_id")} for r in rows])
    st.dataframe(df.drop(columns=["record_id"]),use_container_width=True,hide_index=True)
    if editable:
        options={f'{r.get("record_date")} · {r.get("title")} · {r["record_id"][:6]}':r for r in rows}
        choice=st.selectbox("Select an entry to update or archive",list(options),key=f"edit_{record_type}")
        if choice:
            selected=options[choice]
            from datetime import date
            import json
            statuses=list(dict.fromkeys(ctx.get("settings",{}).get("statuses",[]) + ["deleted"])) or ["active","pending","completed","paused","archived","deleted"]
            status_index=statuses.index(selected.get("status")) if selected.get("status") in statuses else 0
            try: saved_date=date.fromisoformat(str(selected.get("record_date"))[:10])
            except Exception: saved_date=date.today()
            new_title=st.text_input("Title",value=selected.get("title",""),key=f"title_{record_type}")
            c1,c2=st.columns(2)
            with c1:
                new_status=st.selectbox("Status",statuses,index=status_index,key=f"status_{record_type}")
                new_date=st.date_input("Record date",value=saved_date,key=f"date_{record_type}")
            with c2:
                categories=ctx.get("settings",{}).get("categories",["Personal"]) or ["Other"]
                old_cat=selected.get("category","Personal")
                cat_index=categories.index(old_cat) if old_cat in categories else 0
                new_category=st.selectbox("Category",categories,index=cat_index,key=f"category_{record_type}")
                new_notes=st.text_input("Notes",value=selected.get("notes_text",""),key=f"notes_{record_type}")
            details_text=st.text_area("Custom details JSON",value=selected.get("details_json","{}"),key=f"details_{record_type}")
            if st.button("Save changes",key=f"save_{record_type}"):
                try:
                    details=json.loads(details_text or "{}")
                    if not isinstance(details,dict): raise ValueError("Custom details must be a JSON object.")
                    updated=dict(selected); updated.update({"status":new_status,"title":new_title.strip() or selected.get("title"),
                        "record_date":new_date.isoformat(),"category":new_category,"notes_text":new_notes,
                        "details_json":json.dumps(details,ensure_ascii=False)})
                    queue_record(ctx,updated)
                    if record_type=="task" and new_status=="completed" and selected.get("status")!="completed":
                        from services.record_service import make_record
                        completion=make_record("task_completion",updated["title"],record_date=new_date.isoformat(),
                                               parent_id=updated["record_id"],status="completed")
                        queue_record(ctx,completion)
                    st.success("Updated locally. Sync to save.")
                except Exception as exc: st.error(f"Could not save changes: {exc}")
            if st.button("Archive entry",key=f"archive_{record_type}"):
                archive_record(ctx,selected); st.success("Entry archived locally. Sync to save.")
