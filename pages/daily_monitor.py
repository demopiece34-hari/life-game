import streamlit as st
from components.forms import record_form, render_record_list

def render(ctx):
    st.title("Daily Life Monitor")
    st.write("Record activities manually. Fill only the fields that are relevant today.")
    record_form(ctx,"daily_activity","daily activity",[
        ("duration_minutes","Duration (minutes)","number",5),
        ("numeric_value","Quantity / metric value","number",1),
        ("unit","Unit","select",ctx["settings"].get("units",["minutes","steps","km","pages"])),
        ("start_time","Start time","time"),
        ("end_time","End time","time"),
        ("notes_text","Notes","textarea")
    ])
    record_form(ctx,"daily_review","daily review",[
        ("numeric_value","Energy rating (optional, 1–5)","number",1),
        ("notes_text","How did today go?","textarea"),
        ("wins","What went well?","textarea"),
        ("next_step","One small next step","text")
    ])
    render_record_list(ctx,"daily_activity","Activity history")
    render_record_list(ctx,"daily_review","Daily reviews")
