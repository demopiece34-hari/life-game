from __future__ import annotations
from .authentication import AuthService

class UserService:
    def __init__(self, store):
        self.store = store
        self.auth = AuthService(store)

    def get_profile(self, user_id: str, fallback_user: dict | None = None):
        profile = self.store.get("PROFILE", {"Profile ID": "primary-profile"})
        if profile:
            return profile
        fallback_user = fallback_user or self.store.get("USERS", {"User ID": user_id}) or {}
        return {"Profile ID": "primary-profile", "Display Name": fallback_user.get("Display Name", ""),
                "Email": fallback_user.get("Email", ""), "Avatar": fallback_user.get("Avatar", "🙂"),
                "Timezone": fallback_user.get("Timezone", "Asia/Kolkata")}

    def update_profile(self, user_id: str, display_name: str, email: str, avatar: str, timezone: str):
        profile = {**self.get_profile(user_id), "Profile ID": "primary-profile",
                   "Display Name": display_name.strip()[:80], "Email": email.strip()[:160],
                   "Avatar": avatar.strip()[:12], "Timezone": timezone.strip() or "Asia/Kolkata",
                   "Updated At": __import__("utils.dates", fromlist=["now_iso"]).now_iso()}
        # Profile edits touch PROFILE only. Authentication data stays in USERS.
        self.store.upsert("PROFILE", profile)
        return profile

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
