import streamlit as st
from services.search_service import google_search_links
from services.analytics_service import summarize_life

def render(ctx):
    st.title("Smart Search Recommendations")
    summary=summarize_life(list(ctx["records_by_id"].values()))
    topics=[]
    if summary["habits_defined"] and summary["habit_attendance_entries"] < summary["habits_defined"]*3:
        topics.append(("Habit tracking basics","how to build a simple habit tracking system"))
    if summary["tasks"]["pending"]>0:
        topics.append(("Prioritising tasks","simple task prioritisation and weekly planning"))
    if summary["study_minutes"] is None:
        topics.append(("Study planning","beginner study planning and active recall methods"))
    if summary["focus_minutes"] is None:
        topics.append(("Focus techniques","beginner focus techniques and distraction management"))
    if summary["walking_steps"] is None:
        topics.append(("Walking log ideas","how to keep a simple manual walking log"))
    if not topics:
        topics=[("Weekly reflection","weekly reflection and realistic personal improvement plan")]
    st.caption("Recommendations are topic-level search suggestions based on available records, not diagnoses or verified articles.")
    for title,query in topics:
        with st.container(border=True):
            st.markdown(f"**{title}**")
            st.write("Why it appears: this area has limited or pending recorded information. Add more records to make the analysis more specific.")
            for link in google_search_links(query):
                st.markdown(f"- [{link['label']}]({link['url']})")
