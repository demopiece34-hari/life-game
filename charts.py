from __future__ import annotations
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd


def daily_productivity(frame: pd.DataFrame):
    if frame.empty:
        return None
    fig = go.Figure()
    fig.add_trace(go.Scatter(x=frame["date"], y=frame["planned"], name="Planned tasks", mode="lines+markers"))
    fig.add_trace(go.Scatter(x=frame["date"], y=frame["completed"], name="Completed tasks", mode="lines+markers"))
    fig.add_trace(go.Bar(x=frame["date"], y=frame["xp"], name="XP earned", opacity=.35, yaxis="y2"))
    fig.update_layout(title="Daily productivity", yaxis_title="Tasks", yaxis2={"title":"XP", "overlaying":"y", "side":"right"},
                      legend_title="Metric", margin=dict(l=10,r=10,t=50,b=10), height=350)
    return fig


def simple_line(frame: pd.DataFrame, x: str, y: str, title: str, y_label: str = ""):
    if frame.empty:
        return None
    return px.line(frame, x=x, y=y, markers=True, title=title, labels={y:y_label or y, x:"Date"})


def simple_bar(frame: pd.DataFrame, x: str, y: str, title: str):
    if frame.empty:
        return None
    return px.bar(frame, x=x, y=y, title=title)


def donut(frame: pd.DataFrame, names: str, values: str, title: str):
    if frame.empty or frame[values].sum() == 0:
        return None
    return px.pie(frame, names=names, values=values, hole=.55, title=title)


def habit_heatmap(logs: list[dict], user_habits: list[dict], start, end):
    import pandas as pd
    from datetime import timedelta
    if not user_habits:
        return None
    dates = []
    day = start
    while day <= end:
        dates.append(day.isoformat())
        day += timedelta(days=1)
    values = {}
    for row in logs:
        day = row.get("Date", "")[:10]
        hid = row.get("Habit ID", "")
        if day not in dates:
            continue
        status = row.get("Completion Status", "")
        intensity = 1.0 if status == "Completed" else 0.5 if status == "In Progress" else 0.0
        values[(hid, day)] = intensity
    names = [h for h in user_habits if h.get("Active Status", "TRUE").lower() in {"true", "yes", "1"}]
    if not names:
        names = user_habits
    matrix = [[values.get((h.get("Habit ID", ""), day), 0.0) for day in dates] for h in names]
    frame = pd.DataFrame(matrix, index=[h.get("Habit Name", "Habit") for h in names], columns=dates)
    return px.imshow(frame, aspect="auto", color_continuous_scale="Tealgrn", zmin=0, zmax=1,
                     title="Habit activity heatmap", labels={"x":"Date","y":"Habit","color":"Progress"})
