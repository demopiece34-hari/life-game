from services.ai_coach_service import coach_question, compact_life_context

class DummyProvider:
    def __init__(self): self.calls=0
    def chat(self,messages):
        self.calls+=1
        return "Indha period-la sila records irukku; next small step choose pannunga."

def test_identical_analysis_uses_cache():
    provider=DummyProvider()
    cache={}
    settings={"assistant_modules":["study_record"],"assistant_language":"Thanglish","assistant_include_notes":False}
    records=[{"record_id":"1","record_type":"study_record","record_date":"2026-12-18",
              "title":"Maths","duration_minutes":"30","status":"completed","notes_text":"private note"}]
    first=coach_question(records,settings,"Analyse study","last 7 days",provider,cache)
    second=coach_question(records,settings,"Analyse study","last 7 days",provider,cache)
    assert provider.calls==1
    assert second["cached"] is True
    assert first["answer"]==second["answer"]

def test_notes_excluded_by_default():
    settings={"assistant_modules":["personal_note"],"assistant_include_notes":False}
    ctx=compact_life_context([{"record_type":"personal_note","record_date":"2026-12-19",
                               "title":"Private","notes_text":"secret text"}],settings)
    assert ctx["recent_sample"]==[]

def test_notes_inclusion_is_opt_in():
    settings={"assistant_modules":[],"assistant_include_notes":True}
    ctx=compact_life_context([{"record_type":"personal_note","record_date":"2026-12-19",
                               "title":"Private","notes_text":"chosen note"}],settings)
    assert ctx["recent_sample"][0]["notes"]=="chosen note"
