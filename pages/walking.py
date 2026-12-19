import streamlit as st
from components.forms import record_form, render_record_list
from components.charts import line_chart

def render(ctx):
    st.title("Walking & Step Monitor")
    st.caption("Manual entries only; no GPS, phone sensor or background tracking.")
    record_form(ctx,"walking_record","walking entry",[
        ("numeric_value","Step count","number",100),
        ("unit","Metric unit","select",["steps","km"]),
        ("duration_minutes","Walking duration (minutes)","number",5),
        ("target_value","Personal target (optional)","number",100),
        ("notes_text","Notes","textarea")
    ])
    line_chart(list(ctx["records_by_id"].values()),"walking_record","numeric_value","Steps · last 30 days",30)
    render_record_list(ctx,"walking_record","Walking history")
