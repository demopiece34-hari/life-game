import pytest
from utils.validation import parse_custom_json
from config import DATA_HEADERS, CONFIG_HEADERS, DATA_SHEET, CONFIG_SHEET

def test_custom_fields_accept_json_object():
    assert parse_custom_json('{"weather":"sunny"}')=={"weather":"sunny"}

def test_custom_fields_reject_array():
    with pytest.raises(ValueError):
        parse_custom_json('["a","b"]')

def test_only_two_default_tabs_are_declared():
    assert DATA_SHEET=="LG4_LIFE_DATA"
    assert CONFIG_SHEET=="LG4_CONFIG"
    assert len(DATA_HEADERS)==18
    assert CONFIG_HEADERS==["config_key","config_value_json","updated_at"]
