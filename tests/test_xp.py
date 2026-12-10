from utils.calculations import level_from_xp, xp_for_next_level
from services.xp_service import XPService
from utils.ids import stable_id


def test_level_thresholds():
    assert level_from_xp(0) == 1
    assert level_from_xp(99) == 1
    assert level_from_xp(100) == 2
    assert level_from_xp(400) == 3
    assert xp_for_next_level(100) == (2, 0, 300)


def test_xp_transaction_idempotency(store, user):
    xp = XPService(store)
    tx = stable_id("once")
    assert xp.award(user["User ID"], 40, "test", "Only once", transaction_id=tx)
    assert not xp.award(user["User ID"], 40, "test", "Only once", transaction_id=tx)
    assert int(xp.stats(user["User ID"])["Total XP"]) == 40
    assert len(store.list_records("XP_HISTORY", {"User ID":user["User ID"]})) == 1


def test_configurable_level_curve_and_cap():
    assert level_from_xp(100, base_xp=100, curve=1, max_level=10) == 2
    assert level_from_xp(800, base_xp=100, curve=3, max_level=10) == 3
    assert xp_for_next_level(100, base_xp=50, curve=1, max_level=10) == (3, 0, 50)
    assert level_from_xp(100000, base_xp=100, curve=2, max_level=5) == 5


def test_xp_service_uses_saved_level_formula(store, user):
    from services.settings_service import SettingsService
    SettingsService(store).save(user["User ID"], {"Level Base XP":50,"Level Curve":1,"Level Cap":10})
    xp = XPService(store)
    xp.award(user["User ID"], 50, "test", "Custom level settings")
    assert int(xp.stats(user["User ID"])["Current Level"]) == 2
