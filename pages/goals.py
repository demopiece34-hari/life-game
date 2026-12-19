import streamlit as st
from components.forms import record_form, render_record_list
from services.record_service import list_records, make_record, queue_record
from datetime import date

def render(ctx):
    st.title("Goals & Improvement")
    record_form(ctx,"goal","new goal",[
        ("target_value","Target value","number",1),
        ("unit","Unit","text"),
        ("deadline","Deadline (YYYY-MM-DD)","text"),
        ("milestones","Milestones","textarea"),
        ("notes_text","Description","textarea")
    ])
    goals=list_records(ctx,"goal")
    if goals:
        with st.form("goal_progress"):
            selected=st.selectbox("Goal",[g["title"] for g in goals])
            progress=st.number_input("Progress value",min_value=0.0,step=1.0)
            note=st.text_input("Progress note")
            submit=st.form_submit_button("Add progress")
        if submit:
            g=next(x for x in goals if x["title"]==selected)
            rec=make_record("goal_progress",selected,record_date=date.today().isoformat(),
                            parent_id=g["record_id"],numeric_value=progress,notes_text=note)
            queue_record(ctx,rec); st.success("Progress recorded locally.")
    render_record_list(ctx,"goal","Goals")
    render_record_list(ctx,"goal_progress","Goal progress history")
