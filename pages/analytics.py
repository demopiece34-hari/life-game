from components.assistant_avatar import show_avatar
import streamlit as st
from datetime import date, timedelta
from services.analytics_service import summarize_life, in_range
from components.charts import line_chart
import plotly.express as px
import pandas as pd

def render(ctx):
    st.title("Reports & Analytics")
    show_avatar(ctx.get("settings",{}),72)
    period=st.selectbox("Date range",["Last 7 days","Last 30 days","Last 90 days","Last 6 months","Last 1 year","Custom"])
    if period=="Custom":
        c1,c2=st.columns(2)
        start=c1.date_input("From",date.today()-timedelta(days=29))
        end=c2.date_input("To",date.today())
    else:
        days={"Last 7 days":7,"Last 30 days":30,"Last 90 days":90,"Last 6 months":183,"Last 1 year":365}[period]
        end=date.today(); start=end-timedelta(days=days-1)
    if start>end: st.error("Start date must be on or before end date."); return
    rows=in_range(list(ctx["records_by_id"].values()),start,end)
    summary=summarize_life(list(ctx["records_by_id"].values()),start,end)
    st.subheader("Selected period summary")
    c1,c2,c3,c4=st.columns(4)
    c1.metric("Records",summary["records_analysed"])
    c2.metric("Tasks done",summary["tasks"]["completed"])
    c3.metric("Study minutes",summary["study_minutes"] if summary["study_minutes"] is not None else "Not recorded")
    c4.metric("Focus minutes",summary["focus_minutes"] if summary["focus_minutes"] is not None else "Not recorded")
    st.json(summary)
    st.divider()
    tab1,tab2,tab3=st.tabs(["Study","Walking","Task status"])
    with tab1: line_chart(list(ctx["records_by_id"].values()),"study_record","duration_minutes","Study · last 30 days",30)
    with tab2: line_chart(list(ctx["records_by_id"].values()),"walking_record","numeric_value","Walking metric · last 30 days",30)
    with tab3:
        tasks=[r for r in rows if r.get("record_type")=="task"]
        if tasks:
            counts=pd.DataFrame([{"status":r.get("status","unknown")} for r in tasks]).value_counts().reset_index(name="count")
            fig=px.pie(counts,names="status",values="count",title="Task status")
            st.plotly_chart(fig,use_container_width=True)
        else: st.info("No task records in selected period.")
    st.subheader("Export selected date range")
    from services.report_service import export_csv, export_excel, export_json, export_pdf_report
    col1,col2,col3,col4=st.columns(4)
    with col1: st.download_button("CSV",export_csv(rows),"life_game_v4_selected.csv","text/csv")
    with col2: st.download_button("Excel",export_excel(rows,ctx["settings"]),"life_game_v4_selected.xlsx")
    with col3: st.download_button("JSON",export_json(rows,ctx["settings"]),"life_game_v4_selected.json")
    with col4: st.download_button("PDF report",export_pdf_report(rows,ctx["settings"]),"life_game_v4_report.pdf","application/pdf")
    st.subheader("Habit attendance heatmap")
    habit_rows=[r for r in rows if r.get("record_type")=="habit_attendance"]
    if habit_rows:
        hdf=pd.DataFrame([{"date":r.get("record_date"),"habit":r.get("title"),
                           "completed":1 if r.get("status")=="completed" else 0} for r in habit_rows])
        pivot=hdf.pivot_table(index="habit",columns="date",values="completed",aggfunc="max",fill_value=0)
        fig=px.imshow(pivot,aspect="auto",color_continuous_scale="Purples",title="Recorded habit attendance")
        st.plotly_chart(fig,use_container_width=True)
    else: st.info("No habit attendance records in this date range.")
    st.subheader("Study subject analysis")
    study_rows=[r for r in rows if r.get("record_type")=="study_record"]
    if study_rows:
        import json
        subject_data=[]
        for r in study_rows:
            try: details=json.loads(r.get("details_json") or "{}")
            except Exception: details={}
            try: minutes=float(r.get("duration_minutes") or 0)
            except Exception: minutes=0
            subject_data.append({"subject":details.get("subject","Unspecified"),"minutes":minutes})
        sdf=pd.DataFrame(subject_data).groupby("subject",as_index=False)["minutes"].sum()
        fig=px.bar(sdf,x="subject",y="minutes",title="Study minutes by subject")
        st.plotly_chart(fig,use_container_width=True)
    else: st.info("No study records in this date range.")
    st.subheader("Cross-category observations")
    st.write("These are descriptive comparisons only. They do not establish cause and effect.")
    study_dates={r.get("record_date") for r in rows if r.get("record_type")=="study_record"}
    task_dates={r.get("record_date") for r in rows if r.get("record_type")=="task" and r.get("status")=="completed"}
    if study_dates or task_dates:
        st.write(f"Dates with study records: {len(study_dates)}. Dates with completed tasks: {len(task_dates)}.")
        st.write(f"Dates appearing in both groups: {len(study_dates & task_dates)}.")
    else: st.info("Record more study and task entries to explore this comparison.")

    st.divider()
    from pages.reports import render as backup_restore_render
    backup_restore_render(ctx)
