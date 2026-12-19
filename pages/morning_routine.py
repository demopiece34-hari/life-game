import streamlit as st
from components.forms import record_form, render_record_list
from services.record_service import list_records, make_record, queue_record
from datetime import date

def render(ctx):
    st.title("Morning Routine")
    st.caption("Create your own routine items and manually record attendance.")
    with st.expander("Create a routine item",expanded=True):
        record_form(ctx,"routine_definition","routine definition",[
            ("duration_minutes","Usual duration (minutes)","number",5),
            ("unit","Preferred unit","text"),
            ("frequency","Frequency","select",["Daily","Weekdays","Weekends","Custom"]),
            ("notes_text","Description / notes","textarea")
        ])
    routines=list_records(ctx,"routine_definition")
    if routines:
        with st.form("routine_attendance_form"):
            selected=st.selectbox("Routine item",[r["title"] for r in routines])
            attended=st.radio("Attendance",["Completed","Not completed"],horizontal=True)
            d=st.date_input("Date",value=date.today())
            minutes=st.number_input("Time spent (minutes)",min_value=0.0,step=5.0)
            reason=st.text_input("Optional note / reason")
            submit=st.form_submit_button("Save attendance")
        if submit:
            target=next(r for r in routines if r["title"]==selected)
            rec=make_record("routine_attendance",selected,record_date=d.isoformat(),
                parent_id=target["record_id"],status="completed" if attended=="Completed" else "pending",
                duration_minutes=minutes,notes_text=reason)
            queue_record(ctx,rec); st.success("Routine attendance added locally. Sync to save.")
    else: st.info("Create at least one routine item to record attendance.")
    render_record_list(ctx,"routine_definition","Your routine items")
    render_record_list(ctx,"routine_attendance","Attendance history")
