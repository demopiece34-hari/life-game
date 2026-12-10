from services.google_sheets import GoogleSheetsStore

class FakeWorksheet:
    def __init__(self, title):
        self.title = title
        self.rows = []
    def get_all_values(self):
        return [r[:] for r in self.rows]
    def update(self, range_name, values):
        if range_name == "A1":
            if self.rows:
                self.rows[0] = values[0]
            else:
                self.rows = [values[0]]
            return
        import re
        match = re.match(r"A(\d+):([A-Z]+)(\d+)", range_name)
        row_index = int(match.group(1)) - 1
        while len(self.rows) <= row_index:
            self.rows.append([])
        self.rows[row_index] = values[0]
    def append_rows(self, rows, value_input_option=None):
        self.rows.extend([r[:] for r in rows])
    def batch_update(self, data, value_input_option=None):
        import re
        for item in data:
            match = re.match(r"A(\d+):[A-Z]+(\d+)", item["range"])
            row_index = int(match.group(1)) - 1
            while len(self.rows) <= row_index:
                self.rows.append([])
            self.rows[row_index] = item["values"][0][:]
    def delete_rows(self, row_number):
        del self.rows[row_number-1]

class FakeSpreadsheet:
    title = "test-book"
    def __init__(self): self.sheets = {}
    def worksheets(self): return list(self.sheets.values())
    def add_worksheet(self, title, rows, cols):
        ws = FakeWorksheet(title); self.sheets[title] = ws; return ws
    def worksheet(self, title): return self.sheets[title]


def test_google_sheet_schema_create_and_idempotent_upsert():
    book = FakeSpreadsheet()
    store = GoogleSheetsStore(book)
    result = store.ensure_schema()
    assert len(result["created"]) > 10
    row = {"User ID":"u-1", "Total XP":50, "Current Level":1}
    store.upsert("USER_STATS", row)
    store.upsert("USER_STATS", {"User ID":"u-1", "Total XP":70, "Current Level":2})
    records = store.list_records("USER_STATS", use_cache=False)
    assert len(records) == 1
    assert records[0]["Total XP"] == "70"


def test_google_sheet_delete_uses_key_not_persisted_row_id():
    book = FakeSpreadsheet(); store = GoogleSheetsStore(book); store.ensure_schema()
    store.upsert("TASKS", {"Task ID":"task-1", "User ID":"user-1", "Task Name":"A"})
    assert store.delete("TASKS", {"Task ID":"task-1"})
    assert store.list_records("TASKS", use_cache=False) == []


def test_google_sheet_setup_reports_duplicate_stable_ids_without_deleting_rows():
    book = FakeSpreadsheet()
    ws = FakeWorksheet("USERS")
    from config import SHEETS
    headers = SHEETS["USERS"]
    duplicate = ["u-1", "same-name", "Name", "", "user", "2026-01-01", "Active"] + [""] * (len(headers)-7)
    ws.rows = [headers[:], duplicate[:], duplicate[:]]
    book.sheets["USERS"] = ws
    report = GoogleSheetsStore(book).ensure_schema()
    assert any(row["sheet"] == "USERS" and row["key"] == ["u-1"] for row in report["duplicates"])
    assert len(ws.rows) == 3  # setup detects, but never deletes user data
