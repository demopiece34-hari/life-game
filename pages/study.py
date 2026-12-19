import streamlit as st
from components.forms import record_form, render_record_list
from components.charts import line_chart

def render(ctx):
    st.title("Study & Productivity")
    record_form(ctx,"study_record","study session",[
        ("subject","Subject","text"),
        ("topic","Topic","text"),
        ("duration_minutes","Study duration (minutes)","number",5),
        ("revision_status","Revision status","select",["Not revised","In progress","Revised"]),
        ("notes_text","Notes / next topic","textarea")
    ])
    line_chart(list(ctx["records_by_id"].values()),"study_record","duration_minutes","Study time · last 30 days",30)
    render_record_list(ctx,"study_record","Study history")
