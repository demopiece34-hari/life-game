from datetime import date
from services.goal_service import GoalService


def test_goal_progress_is_bounded_and_status_updates(store, user):
    goals = GoalService(store)
    goal = goals.create(user["User ID"], "Build portfolio", "", "Career", date.today(), None, 4)
    changed = goals.update_progress(user["User ID"], goal["Goal ID"], 5)
    assert float(changed["Progress"]) == 100
    assert changed["Status"] == "Completed"
    lowered = goals.update_progress(user["User ID"], goal["Goal ID"], 2)
    assert float(lowered["Progress"]) == 50
    assert lowered["Status"] == "Active"


def test_new_milestone_syncs_against_existing_goal_progress(store, user):
    goals = GoalService(store)
    goal = goals.create(user["User ID"], "Complete course", "", "Learning", date.today(), None, 10)
    goals.update_progress(user["User ID"], goal["Goal ID"], 6)
    milestone = goals.add_milestone(user["User ID"], goal["Goal ID"], "Halfway checkpoint", 5)
    assert float(milestone["Current Value"]) == 5
    assert milestone["Status"] == "Completed"
