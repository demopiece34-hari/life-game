import streamlit as st
from components.forms import record_form, render_record_list

def render(ctx):
    st.title("Task Manager")
    record_form(ctx,"task","new task",[
        ("priority","Priority","select",["Low","Normal","High","Urgent"]),
        ("deadline","Deadline (YYYY-MM-DD)","text"),
        ("estimated_minutes","Estimated duration (minutes)","number",5),
        ("recurrence","Recurrence","select",["None","Daily","Weekly","Monthly"]),
        ("notes_text","Notes","textarea")
    ])
    render_record_list(ctx,"task","Tasks")
