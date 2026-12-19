from services.sheets_service import SheetsService
from config import DATA_HEADERS, CONFIG_HEADERS, DATA_SHEET, CONFIG_SHEET

class Request:
    def __init__(self, result): self.result=result
    def execute(self): return self.result

class FakeValues:
    def __init__(self): self.read_calls=[]; self.write_calls=[]
    def batchGet(self, **kwargs):
        self.read_calls.append(kwargs)
        return Request({"valueRanges":[
            {"values":[DATA_HEADERS,["r1","task","","2026-12-19","Test","","pending","","","","","","","[]","","{}","now","now"]]},
            {"values":[CONFIG_HEADERS,["assistant_name",'"Coach"',"now"]]}
        ]})
    def batchUpdate(self, **kwargs):
        self.write_calls.append(kwargs)
        return Request({"totalUpdatedCells": 4})
    def append(self, **kwargs):
        self.append_calls = getattr(self,"append_calls",[])
        self.append_calls.append(kwargs)
        row_start=10002
        row_end=row_start+len(kwargs["body"]["values"])-1
        return Request({"updates":{"updatedRange":f"'{DATA_SHEET}'!A{row_start}:R{row_end}"}})

class FakeSpreadsheet:
    def __init__(self):
        self.v=FakeValues()
        self.schema_requests=[]
    def get(self, **kwargs):
        return Request({"sheets":[{"properties":{"title":"OldSheet","sheetId":1}}]})
    def batchUpdate(self, **kwargs):
        self.schema_requests.append(kwargs)
        return Request({"replies":[{},{}]})
    def values(self): return self.v

class FakeAPI:
    def __init__(self): self.s=FakeSpreadsheet()
    def spreadsheets(self): return self.s

def test_one_batch_read_for_both_sheets():
    service=SheetsService.__new__(SheetsService)
    service.spreadsheet_id="x"; service.api=FakeAPI()
    service.api_reads=0; service.api_writes=0; service.api_requests=0
    service._row_by_id={}; service._config_row={}
    service._next_data_row=2; service._next_config_row=2
    data=service.load_all()
    assert service.api_reads==1
    assert len(service.api.spreadsheets().v.read_calls)==1
    assert service.api.spreadsheets().v.read_calls[0]["ranges"]==[f"'{DATA_SHEET}'!A1:R10001",f"'{CONFIG_SHEET}'!A:C"]
    assert data["record_count"]==1
    assert data["config_count"]==1
    assert service._row_by_id["r1"]==2

def test_batch_sync_uses_single_write_request():
    service=SheetsService.__new__(SheetsService)
    service.spreadsheet_id="x"; service.api=FakeAPI()
    service.api_reads=0; service.api_writes=0; service.api_requests=0
    service._row_by_id={}; service._config_row={}
    service._next_data_row=2; service._next_config_row=2
    service._history_has_more=False
    record={h:"" for h in DATA_HEADERS}
    record.update({"record_id":"new1","record_type":"task","title":"New task","record_date":"2026-12-19"})
    result=service.sync_changes({"new1":{"record":record,"row":None}},{"assistant_name":"Coach"})
    assert result["written"]==2
    assert service.api_writes==1
    assert len(service.api.spreadsheets().v.write_calls)==1


def test_schema_adds_only_the_two_v4_tabs_and_preserves_existing_tabs():
    service=SheetsService.__new__(SheetsService)
    service.spreadsheet_id="x"; service.api=FakeAPI()
    service.api_reads=0; service.api_writes=0; service.api_requests=0
    result=service.ensure_schema()
    requests=service.api.spreadsheets().schema_requests[0]["body"]["requests"]
    titles=[r["addSheet"]["properties"]["title"] for r in requests]
    assert titles==[DATA_SHEET,CONFIG_SHEET]
    assert result["preserved_existing_sheets"]==["OldSheet"]
    assert all("deleteSheet" not in r for r in requests)


def test_new_records_append_safely_when_older_history_is_not_loaded():
    service=SheetsService.__new__(SheetsService)
    service.spreadsheet_id="x"; service.api=FakeAPI()
    service.api_reads=0; service.api_writes=0; service.api_requests=0
    service._row_by_id={}; service._config_row={}
    service._next_data_row=10002; service._next_config_row=2
    service._history_has_more=True; service._next_page_row=10002
    record={h:"" for h in DATA_HEADERS}
    record.update({"record_id":"newlarge","record_type":"task","title":"New task","record_date":"2026-12-19"})
    result=service.sync_changes({"newlarge":{"record":record,"row":None}}, {})
    assert result["append_rows"]==1
    assert service._row_by_id["newlarge"]==10002
    assert len(service.api.spreadsheets().v.append_calls)==1
