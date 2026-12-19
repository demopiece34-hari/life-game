import streamlit as st
from components.forms import record_form, render_record_list
from services.record_service import list_records, make_record, queue_record
from datetime import date

def render(ctx):
    st.title("Habit Tracker")
    st.write("Create habits, then record attendance manually. Missing entries are not treated as missed days.")
    record_form(ctx,"habit_definition","habit definition",[
        ("frequency","Frequency","select",["Daily","Weekdays","Weekends","Weekly","Custom"]),
        ("numeric_value","Optional target value","number",1),
        ("unit","Target unit","text"),
        ("notes_text","Description","textarea")
    ])
    habits=list_records(ctx,"habit_definition")
    if habits:
        with st.form("habit_log_form"):
            selected=st.selectbox("Habit",[h["title"] for h in habits])
            status=st.radio("Today’s result",["Completed","Not completed","Partially completed"],horizontal=True)
            d=st.date_input("Date",value=date.today())
            amount=st.number_input("Value (optional)",min_value=0.0,step=1.0)
            note=st.text_input("Optional note")
            submit=st.form_submit_button("Record habit attendance")
        if submit:
            h=next(x for x in habits if x["title"]==selected)
            record=make_record("habit_attendance",selected,record_date=d.isoformat(),parent_id=h["record_id"],
                status={"Completed":"completed","Not completed":"pending","Partially completed":"active"}[status],
                numeric_value=amount,notes_text=note)
            queue_record(ctx,record); st.success("Habit attendance added locally. Sync to save.")
    else: st.info("Create a habit above to begin tracking.")
    render_record_list(ctx,"habit_definition","Habits")
    render_record_list(ctx,"habit_attendance","Habit attendance")
