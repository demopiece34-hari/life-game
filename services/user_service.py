from __future__ import annotations
from .authentication import AuthService

class UserService:
    def __init__(self, store):
        self.store = store
        self.auth = AuthService(store)

    def update_profile(self, user_id: str, display_name: str, email: str, avatar: str, timezone: str):
        user = self.store.get("USERS", {"User ID": user_id})
        if not user:
            raise PermissionError("User account was not found.")
        user.update({"Display Name": display_name.strip()[:80], "Email": email.strip()[:160],
                     "Avatar": avatar.strip()[:12], "Timezone": timezone.strip() or "Asia/Kolkata"})
        self.store.upsert("USERS", user)
        return {k: v for k, v in user.items() if k != "Password Hash"}

    def change_password(self, user_id: str, current_password: str, new_password: str):
        from .authentication import verify_password, hash_password
        user = self.store.get("USERS", {"User ID": user_id})
        if not user or not verify_password(current_password, user.get("Password Hash", "")):
            raise ValueError("Current password is incorrect.")
        user["Password Hash"] = hash_password(new_password)
        user["Password Updated At"] = __import__("utils.dates", fromlist=["now_iso"]).now_iso()
        user["Failed Login Attempts"] = 0
        user["Locked Until"] = ""
        self.store.upsert("USERS", user)
