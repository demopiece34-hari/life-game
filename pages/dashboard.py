import streamlit as st
from datetime import date, timedelta
from services.analytics_service import summarize_life, in_range
from services.record_service import list_records
from components.charts import line_chart
from components.assistant_avatar import show_avatar

def render(ctx):
    st.title("Life Dashboard")
    st.caption("Your manually recorded life data, summarized from the local cache.")
    records=list(ctx["records_by_id"].values())
    today=date.today()
    today_rows=in_range(records,today,today)
    summary=summarize_life(records,today-timedelta(days=6),today)
    widgets=ctx["settings"].get("dashboard",{}).get("visible_widgets",["today","habits","tasks","study","walking","goals"])
    widget_values={
        "today":("Today's entries",len(today_rows)),
        "tasks":("Tasks completed",summary["tasks"]["completed"]),
        "habits":("Habit entries",summary["habit_attendance_entries"]),
        "study":("Study time",f'{summary["study_minutes"]} min' if summary["study_minutes"] is not None else "Not recorded"),
        "walking":("Walking steps",f'{summary["walking_steps"]:,.0f}' if summary["walking_steps"] is not None else "Not recorded"),
        "goals":("Active goals",summary["goals_active"])
    }
    selected_widgets=[widget_values[x] for x in widgets if x in widget_values]
    if selected_widgets:
        cols=st.columns(min(4,len(selected_widgets)))
        for i,(label,value) in enumerate(selected_widgets):
            cols[i%len(cols)].metric(label,value)
    else:
        st.info("No dashboard widgets are enabled. Change them in Customization & Settings.")
    st.divider()
    a,b=st.columns([1,2])
    with a:
        show_avatar(ctx["settings"])
        st.markdown(f"**{ctx['settings'].get('assistant_name','Life Coach')}**")
        st.caption("AI Coach · Manual data only")
        st.write("Use the AI Coach page to ask questions about your recorded activities.")
    with b:
        st.subheader("7-day snapshot")
        st.write(f"Habits: {summary['habit_attendance_entries']} attendance entries · Morning routines: {summary['routine_attendance_entries']} entries")
        st.write(f"Tasks: {summary['tasks']['completed']} completed / {summary['tasks']['total']} recorded")
        st.write(f"Study: {summary['study_minutes'] if summary['study_minutes'] is not None else 'Not recorded'} minutes · Focus: {summary['focus_minutes'] if summary['focus_minutes'] is not None else 'Not recorded'} minutes")
        st.write(f"Goals: {summary['goals_active']} active of {summary['goals_total']} recorded")
        st.caption("Missing information is shown as 'Not recorded', never assumed to be zero.")
    st.divider()
    tabs=st.tabs(["Study trend","Walking trend","Focus trend"])
    with tabs[0]: line_chart(records,"study_record","duration_minutes","Study time · 30 days")
    with tabs[1]: line_chart(records,"walking_record","numeric_value","Steps · 30 days")
    with tabs[2]: line_chart(records,"focus_record","duration_minutes","Focus time · 30 days")
    st.subheader("Recent entries")
    recent=sorted([r for r in records if r.get("status")!="deleted"],key=lambda x:x.get("created_at",""),reverse=True)[:10]
    if recent:
        import pandas as pd
        st.dataframe(pd.DataFrame([{"Date":r.get("record_date"),"Type":r.get("record_type","").replace("_"," ").title(),
                                    "Title":r.get("title"),"Status":r.get("status")} for r in recent]),
                     use_container_width=True,hide_index=True)
    else: st.info("Start by adding a manual entry in Daily Life Monitor, Tasks, Habits or Study.")
