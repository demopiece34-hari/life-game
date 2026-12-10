from __future__ import annotations
import hashlib
import hmac
import secrets
from datetime import date, datetime, timedelta, timezone
from utils.ids import new_id
from utils.dates import now_iso

ITERATIONS = 310_000


def hash_password(password: str, salt: str | None = None) -> str:
    if len(password) < 10:
        raise ValueError("Password must contain at least 10 characters.")
    salt = salt or secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), ITERATIONS).hex()
    return f"pbkdf2_sha256${ITERATIONS}${salt}${digest}"


def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt, expected = encoded.split("$", 3)
        if algorithm != "pbkdf2_sha256":
            return False
        actual = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations)).hex()
        return hmac.compare_digest(actual, expected)
    except Exception:
        return False


class AuthService:
    def __init__(self, store):
        self.store = store

    def users(self):
        # Single-user mode uses the first configured owner. Additional legacy rows
        # are retained but are not offered as separate login identities.
        return self.store.list_records("USERS")[:1]

    def create_user(self, username: str, password: str, display_name: str, email: str = "", timezone: str = "Asia/Kolkata") -> dict:
        username = username.strip().lower()
        existing_users = self.users()
        if existing_users:
            raise ValueError("LIFE GAME is configured for one owner account only. Additional accounts are disabled.")
        if not username or len(username) < 3:
            raise ValueError("Username must contain at least 3 characters.")
        record = {
            "User ID": new_id(), "Username": username, "Display Name": display_name.strip() or username,
            "Email": email.strip(), "Created Date": date.today().isoformat(),
            "Account Status": "Active", "Avatar": "🙂", "Timezone": timezone,
            "Last Login": "", "Password Hash": hash_password(password), "Failed Login Attempts": 0,
            "Locked Until": "", "Password Updated At": now_iso(timezone),
        }
        self.store.upsert("USERS", record)
        self.store.upsert("USER_STATS", {"User ID": record["User ID"], "Current Level": 1, "Total XP": 0,
                                           "Current Streak": 0, "Best Streak": 0, "Total Tasks Completed": 0,
                                           "Total Focus Minutes": 0, "Total Habits Completed": 0,
                                           "Weekly Completion Rate": 0, "Updated At": now_iso(timezone)})
        self.store.upsert("SETTINGS", {"User ID": record["User ID"], "Theme": "Dark"})
        self.store.upsert("PROFILE", {"Profile ID": "primary-profile", "Display Name": record["Display Name"],
            "Email": record["Email"], "Avatar": record["Avatar"], "Timezone": record["Timezone"],
            "Updated At": now_iso(timezone)})
        return {k: v for k, v in record.items() if k != "Password Hash"}

    def authenticate(self, username: str, password: str) -> dict | None:
        username = username.strip().lower()
        for user in self.users():
            if user.get("Username", "").lower() != username:
                continue
            if user.get("Account Status", "Active") != "Active":
                return None
            now = datetime.now(timezone.utc)
            try:
                locked_until = datetime.fromisoformat(user.get("Locked Until", "").replace("Z", "+00:00"))
                if locked_until.tzinfo is None:
                    locked_until = locked_until.replace(tzinfo=timezone.utc)
                if locked_until > now:
                    return None
            except Exception:
                pass
            if verify_password(password, user.get("Password Hash", "")):
                user["Last Login"] = now_iso(user.get("Timezone") or "Asia/Kolkata")
                user["Failed Login Attempts"] = 0
                user["Locked Until"] = ""
                self.store.upsert("USERS", user)
                return {k: v for k, v in user.items() if k != "Password Hash"}
            attempts = int(float(user.get("Failed Login Attempts", 0) or 0)) + 1
            user["Failed Login Attempts"] = attempts
            if attempts >= 5:
                user["Locked Until"] = (now + timedelta(minutes=15)).isoformat(timespec="seconds")
                user["Failed Login Attempts"] = 0
            self.store.upsert("USERS", user)
            return None
        return None
