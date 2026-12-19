from components.assistant_avatar import show_avatar
import streamlit as st
from services.record_service import list_records, queue_record, make_record
from datetime import date

def render(ctx):
    st.title("AI Life Analysis & Suggestions Inbox")
    show_avatar(ctx.get("settings",{}),72)
    st.caption("AI suggestions remain pending until you explicitly approve or reject them.")
    suggestions=list_records(ctx,"ai_suggestion")
    if not suggestions:
        st.info("No AI suggestions saved yet. Ask the AI Coach, then save a suggestion for review.")
    for s in suggestions:
        if s.get("status") in ("completed","archived"): continue
        with st.container(border=True):
            st.markdown(f"**{s.get('title')}** · {s.get('record_date')}")
            st.write(s.get("notes_text",""))
            a,b,c,d=st.columns(4)
            with a:
                if st.button("Accept",key="accept_"+s["record_id"]):
                    updated=dict(s); updated["status"]="completed"
                    queue_record(ctx,updated); st.success("Accepted. Choose a conversion action below if needed.")
            with b:
                if st.button("Reject",key="reject_"+s["record_id"]):
                    updated=dict(s); updated["status"]="archived"
                    queue_record(ctx,updated); st.success("Suggestion rejected and archived.")
            with c:
                if st.button("Convert to task",key="task_"+s["record_id"]):
                    rec=make_record("task",s.get("notes_text","Approved AI action")[:100],
                        record_date=date.today().isoformat(),status="pending",
                        notes_text="Created from an AI suggestion after user approval.",
                        details={"source_suggestion_id":s["record_id"]})
                    queue_record(ctx,rec)
                    updated=dict(s); updated["status"]="completed"; queue_record(ctx,updated)
                    st.success("Task created locally. Sync to save.")
            with d:
                if st.button("Convert to habit",key="habit_"+s["record_id"]):
                    rec=make_record("habit_definition",s.get("notes_text","Approved habit")[:100],
                        record_date=date.today().isoformat(),status="active",
                        details={"source_suggestion_id":s["record_id"],"frequency":"Custom"})
                    queue_record(ctx,rec)
                    updated=dict(s); updated["status"]="completed"; queue_record(ctx,updated)
                    st.success("Habit created locally. Sync to save.")
    st.divider()
    st.subheader("Full-life analysis")
    st.write("For a Thanglish explanation based on the selected period, open AI Personal Coach and choose “Full Life Analysis” in your question.")
    from services.analytics_service import summarize_life
    st.json(summarize_life(list(ctx["records_by_id"].values())))
