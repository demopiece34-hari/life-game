from services.google_sheets import GoogleSheetsStore

class FakeWorksheet:
    def __init__(self, title):
        self.title = title
        self.rows = []
        self.read_calls = 0
        self.write_calls = 0
        self.batch_calls = 0
    def get_all_values(self):
        self.read_calls += 1
        return [r[:] for r in self.rows]
    def update(self, range_name, values):
        self.write_calls += 1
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
        self.write_calls += 1
        self.rows.extend([r[:] for r in rows])
    def batch_update(self, data, value_input_option=None):
        self.write_calls += 1
        self.batch_calls += 1
        import re
        for item in data:
            match = re.match(r"A(\d+):[A-Z]+(\d+)", item["range"])
            row_index = int(match.group(1)) - 1
            while len(self.rows) <= row_index:
                self.rows.append([])
            self.rows[row_index] = item["values"][0][:]
    def delete_rows(self, row_number):
        self.write_calls += 1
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


def test_targeted_read_cache_does_not_touch_unrelated_sheets():
    book = FakeSpreadsheet(); store = GoogleSheetsStore(book); store.ensure_schema()
    for sheet in book.sheets.values():
        sheet.read_calls = 0
    store.upsert("TASKS", {"Task ID":"one", "Task Name":"Only task"})
    # A targeted refresh touches the TASKS worksheet only.
    task_rows = store.refresh_sheet("TASKS")
    assert len(task_rows) == 1
    assert book.sheets["TASKS"].read_calls == 1
    assert sum(ws.read_calls for name, ws in book.sheets.items() if name != "TASKS") == 0
    # Subsequent reads reuse the worksheet cache; get() does not force a new API read.
    assert store.get("TASKS", {"Task ID":"one"})["Task Name"] == "Only task"
    assert store.list_records("TASKS")[0]["Task ID"] == "one"
    assert book.sheets["TASKS"].read_calls == 1


def test_cached_row_index_makes_repeated_upserts_targeted_writes():
    book = FakeSpreadsheet(); store = GoogleSheetsStore(book); store.ensure_schema()
    store.upsert("TASKS", {"Task ID":"one", "Task Name":"Before"})
    store.refresh_sheet("TASKS")
    sheet = book.sheets["TASKS"]
    reads_before = sheet.read_calls
    store.upsert("TASKS", {"Task ID":"one", "Task Name":"After"})
    assert sheet.read_calls == reads_before  # no second worksheet read for row lookup
    assert sheet.batch_calls == 1
    assert store.get("TASKS", {"Task ID":"one"})["Task Name"] == "After"
    assert store.usage_stats()["batch_requests"] >= 1


def test_explicit_refresh_reads_only_selected_sheet():
    book = FakeSpreadsheet(); store = GoogleSheetsStore(book); store.ensure_schema()
    for sheet in book.sheets.values():
        sheet.read_calls = 0
    store.refresh_sheet("HABITS")
    assert book.sheets["HABITS"].read_calls == 1
    assert sum(ws.read_calls for name, ws in book.sheets.items() if name != "HABITS") == 0


def test_single_owner_mode_does_not_partition_list_reads_by_user_id(store):
    store.upsert("TASKS", {"Task ID":"mine", "User ID":"owner", "Task Name":"Mine"})
    store.upsert("TASKS", {"Task ID":"legacy", "User ID":"old-user", "Task Name":"Legacy row"})
    assert len(store.list_records("TASKS", {"User ID":"owner"})) == 2


def test_task_completion_writes_only_related_tabs_when_cache_is_warm():
    from datetime import date
    from services.task_service import TaskService

    book = FakeSpreadsheet(); store = GoogleSheetsStore(book); store.ensure_schema()
    store.upsert("SETTINGS", {"User ID": "owner", "XP Multiplier": "1", "Level Base XP": "100", "Level Curve": "2", "Level Cap": "100"})
    store.upsert("USER_STATS", {"User ID": "owner", "Current Level": 1, "Total XP": 0,
                                "Current Streak": 0, "Best Streak": 0, "Total Tasks Completed": 0})
    store.upsert("TASKS", {"Task ID": "task-1", "User ID": "owner", "Task Name": "One task",
                          "XP Reward": 25, "Start Date": "2026-12-10", "Status": "Active"})
    # Setup primed the worksheet cache. Reset observable calls to isolate one completion.
    for ws in book.sheets.values():
        ws.read_calls = 0
        ws.write_calls = 0
        ws.batch_calls = 0

    TaskService(store).complete("owner", "task-1", date(2026, 12, 10))

    expected_writes = {"TASK_COMPLETIONS", "XP_HISTORY", "USER_STATS", "DAILY_SUMMARIES"}
    actual_writes = {name for name, ws in book.sheets.items() if ws.write_calls}
    assert actual_writes == expected_writes
    assert all(ws.read_calls == 0 for ws in book.sheets.values())
