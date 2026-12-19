import streamlit as st, time
from datetime import date
from services.record_service import make_record, queue_record
from components.forms import render_record_list

def render(ctx):
    st.title("Focus Manager")
    st.caption("Optional timer is user-operated. It only records a session when you press Save.")
    topic=st.text_input("Focus topic",key="focus_topic")
    if "focus_started_at" not in st.session_state: st.session_state["focus_started_at"]=None
    c1,c2=st.columns(2)
    with c1:
        if st.button("Start focus session",disabled=st.session_state["focus_started_at"] is not None):
            st.session_state["focus_started_at"]=time.time()
            st.success("Focus session started. Return and press Stop when you finish.")
    with c2:
        if st.button("Stop and save",disabled=st.session_state["focus_started_at"] is None):
            elapsed=max(1,int((time.time()-st.session_state["focus_started_at"])/60))
            rec=make_record("focus_record",topic.strip() or "Focus session",record_date=date.today().isoformat(),
                            duration_minutes=elapsed,notes_text="Saved by user-operated timer.")
            queue_record(ctx,rec); st.session_state["focus_started_at"]=None
            st.success(f"Saved {elapsed} minutes locally. Sync to save to Sheets.")
    if st.session_state["focus_started_at"] is not None:
        st.info("Timer is active in this session. It is not running in the background.")
    render_record_list(ctx,"focus_record","Focus history")
