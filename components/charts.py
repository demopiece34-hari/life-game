import streamlit as st
import plotly.express as px
import pandas as pd
from services.analytics_service import daily_series

def line_chart(records, record_type, metric="duration_minutes", title="Trend", days=30):
    df=daily_series(records,record_type,metric,days)
    if df.empty:
        st.info(f"No {record_type.replace('_',' ')} data recorded in this period.")
        return
    fig=px.line(df,x="date",y="value",markers=True,title=title)
    fig.update_layout(xaxis_title="Date",yaxis_title=metric.replace("_"," ").title(),height=310)
    st.plotly_chart(fig,use_container_width=True)
