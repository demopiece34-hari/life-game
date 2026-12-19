from datetime import date, timedelta

def period_dates(period, custom_start=None, custom_end=None):
    end=date.today()
    days={"Today":1,"Yesterday":1,"Last 7 days":7,"Last 30 days":30,"Last 90 days":90,
          "Last 6 months":183,"Last 1 year":365}
    if period=="Yesterday": end-=timedelta(days=1)
    if period=="Custom": return custom_start,custom_end
    start=end-timedelta(days=days.get(period,7)-1)
    return start,end
