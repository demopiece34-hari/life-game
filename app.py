from __future__ import annotations
import json, streamlit as st
from config import APP_NAME, DEFAULT_SETTINGS
from services.sheets_service import create_sheets_service, SheetsSetupError
from services.record_service import parse_json
from components.navigation import navigation
from components.read_activity import render_read_activity

st.set_page_config(page_title=APP_NAME, page_icon="🎮", layout="wide", initial_sidebar_state="expanded")
st.markdown("""
<style>
.block-container {padding-top:1.3rem; padding-bottom:2rem; max-width:1500px;}
div[data-testid="stMetric"] {background:rgba(120,90,190,.07); padding:12px 14px; border-radius:14px;}
.stButton>button {border-radius:10px; min-height:2.4rem;}
div[data-testid="stSidebar"] {border-right:1px solid rgba(130,130,130,.16);}
</style>
""", unsafe_allow_html=True)

def empty_context():
    return {"loaded":False,"sheets_service":None,"records_by_id":{},"record_rows":{},
            "pending_records":{},"pending_configs":{},"settings":dict(DEFAULT_SETTINGS),
            "load_meta":{},"read_history":[],"dirty":False,"schema_meta":{}}

if "lg4_ctx" not in st.session_state:
    st.session_state["lg4_ctx"]=empty_context()
ctx=st.session_state["lg4_ctx"]

def configured_app_password():
    try:
        return str(st.secrets.get("app",{}).get("password","") or "")
    except Exception:
        return os.getenv("LIFE_GAME_APP_PASSWORD","")

# Optional single-user gate. No usernames, user IDs, or role system.
import os
from services.auth_service import verify_single_user_password
required_password=configured_app_password()
if required_password and not st.session_state.get("lg4_authenticated",False):
    st.title("LIFE GAME V4 · Private access")
    supplied=st.text_input("App password",type="password")
    if st.button("Unlock LIFE GAME V4",type="primary"):
        if verify_single_user_password(supplied,required_password):
            st.session_state["lg4_authenticated"]=True
            st.rerun()
        else:
            st.error("Incorrect password.")
    st.caption("Single-user password gate. This is not a user-account or role system.")
    st.stop()

theme=ctx.get("settings",{}).get("dashboard",{}).get("theme","light")
if theme=="dark":
    st.markdown("""
    <style>
    .stApp {background-color:#10121B;color:#F2F2F7;}
    div[data-testid="stMetric"] {background:rgba(160,140,220,.13);}
    </style>
    """,unsafe_allow_html=True)

def merge_settings(config_rows):
    settings=dict(DEFAULT_SETTINGS)
    for row in config_rows:
        key=row.get("config_key")
        if not key: continue
        value=parse_json(row.get("config_value_json"),row.get("config_value_json"))
        if key in ("ai","avatar","dashboard") and isinstance(value,dict):
            merged=dict(settings.get(key,{})); merged.update(value); settings[key]=merged
        else: settings[key]=value
    return settings

def load_cloud_data():
    history=list(ctx.get("read_history",[]))
    service=ctx.get("sheets_service")
    if service is None:
        service=create_sheets_service()
        # First call is strictly read-only. Only after this succeeds may V4 create
        # its two worksheets; all unrelated legacy worksheets remain untouched.
        preflight=service.test_connection_readonly()
        meta=service.ensure_schema(metadata=preflight.get("metadata"))
    else:
        meta=ctx.get("schema_meta",{})
    data=service.load_all()
    from services.cache_service import load_pending
    restored=load_pending()
    history.append({"read_at":data["read_at"],"worksheet_names":data["worksheet_names"],
                    "record_count":data["record_count"],"config_count":data["config_count"]})
    ctx.update({"loaded":True,"sheets_service":service,
                "records_by_id":{r["record_id"]:r for r in data["records"] if r.get("record_id")},
                "record_rows":dict(service._row_by_id),
                "pending_records":restored["pending_records"],"pending_configs":restored["pending_configs"],
                "settings":merge_settings(data["configs"]),
                "load_meta":data,"read_history":history,"dirty":False,"schema_meta":meta})
    for rid,item in restored["pending_records"].items():
        if isinstance(item,dict) and isinstance(item.get("record"),dict):
            ctx["records_by_id"][rid]=item["record"]
    for key,value in restored["pending_configs"].items():
        ctx["settings"][key]=value
    ctx["dirty"]=bool(restored["pending_records"] or restored["pending_configs"])
    st.session_state["lg4_ctx"]=ctx

def load_more_history():
    if not ctx.get("loaded"): st.error("Load Google Sheets data first."); return
    try:
        batch=ctx["sheets_service"].load_more_history()
        for record in batch.get("records",[]):
            ctx["records_by_id"][record["record_id"]]=record
        ctx["record_rows"]=dict(ctx["sheets_service"]._row_by_id)
        ctx["load_meta"]["read_at"]=batch.get("read_at")
        ctx["load_meta"]["worksheet_names"]=batch.get("worksheet_names",[])
        ctx["load_meta"]["record_count"]=len(ctx["records_by_id"])
        ctx["load_meta"]["history_has_more"]=batch.get("history_has_more",False)
        ctx["load_meta"]["next_page_row"]=batch.get("next_page_row")
        ctx.setdefault("read_history",[]).append({
            "read_at":batch.get("read_at"),"worksheet_names":batch.get("worksheet_names",[]),
            "record_count":batch.get("record_count",0),"config_count":"cached"
        })
        st.success(f"Loaded {batch.get('record_count',0)} more records into the cache.")
    except Exception as exc:
        st.error(f"History page load failed. Existing cache is preserved: {exc}")

def sync_changes():
    if not ctx.get("loaded"): st.error("Load Google Sheets data first."); return
    try:
        result=ctx["sheets_service"].sync_changes(ctx["pending_records"],ctx["pending_configs"])
        # Successful batch write: update cached timestamps and clear only after success.
        from datetime import datetime, timezone
        for rid,item in ctx["pending_records"].items():
            if rid in ctx["records_by_id"]:
                ctx["records_by_id"][rid]["updated_at"]=datetime.now(timezone.utc).isoformat()
        ctx["record_rows"]=dict(ctx["sheets_service"]._row_by_id)
        ctx["pending_records"]={}; ctx["pending_configs"]={}; ctx["dirty"]=False
        from services.cache_service import clear_pending
        clear_pending()
        st.success(f"Sync complete. {result.get('written',0)} record/config changes saved with {result.get('api_calls',0)} Sheets write request(s); {result.get('append_rows',0)} new row(s) safely appended.")
    except Exception as exc:
        st.error(f"Sync failed. Pending changes are preserved for retry. Details: {exc}")

st.title("LIFE GAME V4")
st.caption("AI Personal Life Coach · Manual life monitoring · Two-worksheet Google Sheets database")

with st.sidebar:
    st.markdown("## LIFE GAME V4")
    if not required_password:
        st.warning("App password is not configured. Set [app].password in Secrets before using this app with private data.")
    if required_password and st.button("LOG OUT",use_container_width=True):
        if ctx.get("dirty"):
            st.warning("Pending edits are saved to local recovery storage where available. Sync before logout when possible.")
        st.session_state["lg4_authenticated"]=False
        st.rerun()
    if not ctx["loaded"]:
        st.info("Cloud data has not been loaded in this session.")
        if st.button("LOAD LIFE DATA",type="primary",use_container_width=True):
            with st.spinner("Connecting and loading the two V4 worksheets..."):
                try: load_cloud_data(); st.success("Google Sheets data loaded.")
                except Exception as exc: st.error(f"Load failed: {exc}")
            st.rerun()
        st.markdown("**Connection setup**")
        st.caption("Add `[google_sheets].spreadsheet_id` and `[gcp_service_account]` to Streamlit Secrets.")
    else:
        st.success("Google Sheets connected · Cached data active")
        st.caption(f"Last actual cloud read: {ctx.get('load_meta',{}).get('read_at','unknown')}")
        if st.button("SYNC CHANGES",type="primary",use_container_width=True):
            sync_changes()
        if ctx.get("load_meta",{}).get("history_has_more"):
            if st.button("LOAD NEXT HISTORY PAGE",use_container_width=True):
                load_more_history()
                st.rerun()
        if st.button("REFRESH DATA",use_container_width=True):
            if ctx["dirty"]:
                st.session_state["lg4_confirm_refresh"]=True
            else:
                try: load_cloud_data(); st.rerun()
                except Exception as exc: st.error(str(exc))
        if st.session_state.get("lg4_confirm_refresh"):
            st.warning("Refreshing will discard pending local changes. Sync or export first.")
            if st.button("Confirm refresh and discard pending changes",key="confirm_refresh_now"):
                st.session_state["lg4_confirm_refresh"]=False
                from services.cache_service import clear_pending
                clear_pending()
                try: load_cloud_data(); st.rerun()
                except Exception as exc: st.error(str(exc))
            if st.button("Cancel refresh",key="cancel_refresh_now"):
                st.session_state["lg4_confirm_refresh"]=False
        with st.expander("READ ACTIVITY"):
            render_read_activity(ctx)
    st.divider()
    if ctx["loaded"]:
        selected=navigation(ctx["settings"])
        st.caption(f"Pending local changes: {len(ctx['pending_records'])+len(ctx['pending_configs'])}")
    else:
        selected=None
        st.caption("Load data to open the application modules.")

if not ctx["loaded"]:
    st.subheader("Start with a fresh LIFE GAME V4 database")
    st.markdown("""
    1. Configure your Google service account and spreadsheet ID in Streamlit Secrets.
    2. Press **LOAD LIFE DATA**. V4 creates only `LG4_LIFE_DATA` and `LG4_CONFIG` if missing.
    3. Existing worksheets are left untouched.
    4. Record activities manually, then press **SYNC CHANGES** to batch-save them.
    """)
    st.info("The actual spreadsheet ID was not present in the uploaded ZIP. Enter your existing target ID in Secrets; no old worksheet names or data are needed.")
else:
    mapping={
      "Life Dashboard":("pages.dashboard","render"),
      "AI Personal Coach":("pages.ai_coach","render"),
      "Daily Life Monitor":("pages.daily_monitor","render"),
      "Morning Routine":("pages.morning_routine","render"),
      "Habit Tracker":("pages.habits","render"),
      "Task Manager":("pages.tasks","render"),
      "Walking & Step Monitor":("pages.walking","render"),
      "Study & Productivity":("pages.study","render"),
      "Goals & Improvement":("pages.goals","render"),
      "Weekly Planner":("pages.planner","render"),
      "Focus Manager":("pages.focus","render"),
      "Daily Journal & Notes":("pages.notes","render"),
      "AI Life Analysis":("pages.ai_analysis","render"),
      "Smart Search Recommendations":("pages.recommendations","render"),
      "Reports & Analytics":("pages.analytics","render"),
      "Customization & Settings":("pages.settings","render"),
    }
    reverse={ctx["settings"].get("module_names",{}).get(k,k):k for k in mapping}
    canonical=reverse.get(selected,selected)
    if canonical in mapping:
        import importlib
        module_name,_=mapping[canonical]
        module=importlib.import_module(module_name)
        module.render(ctx)
    if ctx["dirty"]:
        from services.cache_service import save_pending
        try: save_pending(ctx["pending_records"],ctx["pending_configs"])
        except Exception as exc: st.warning(f"Pending edits are still in this session but could not be saved to local recovery storage: {exc}")
        st.warning("You have unsynced local changes. Press SYNC CHANGES in the sidebar. Changes remain pending if the write fails.")
