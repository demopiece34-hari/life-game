import streamlit as st
from datetime import date, timedelta
from services.record_service import list_records
import pandas as pd

def render(ctx):
    st.title("Weekly Planner")
    start=st.date_input("Week starting",value=date.today()-timedelta(days=date.today().weekday()))
    end=start+timedelta(days=6)
    rows=[r for r in list_records(ctx,"task") if start.isoformat()<=r.get("record_date","")<=end.isoformat()]
    st.caption(f"{start.isoformat()} to {end.isoformat()}")
    if rows:
        st.dataframe(pd.DataFrame([{"Date":r.get("record_date"),"Task":r.get("title"),
                                    "Status":r.get("status"),"Category":r.get("category")} for r in rows]),
                     use_container_width=True,hide_index=True)
    else: st.info("No tasks recorded in this week. Add tasks in Task Manager.")
    st.write("Tip: record a deadline in the task custom details so it can be reviewed during planning.")
