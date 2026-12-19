from datetime import date, timedelta
from services.analytics_service import completion_stats, in_range, summarize_life

def test_completion_stats_handles_empty_without_fake_zero_percent():
    result=completion_stats([])
    assert result["total"]==0
    assert result["completion_rate"] is None

def test_completion_stats_counts_completed():
    rows=[{"status":"completed"},{"status":"pending"},{"status":"completed"}]
    result=completion_stats(rows)
    assert result["total"]==3 and result["completed"]==2
    assert result["completion_rate"]==66.7

def test_missing_study_data_is_none_not_zero():
    result=summarize_life([])
    assert result["study_minutes"] is None
    assert result["walking_steps"] is None

def test_in_range_filters_dates():
    today=date.today()
    rows=[{"record_date":today.isoformat()},{"record_date":(today-timedelta(days=5)).isoformat()}]
    assert len(in_range(rows,today,today))==1
