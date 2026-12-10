from services.authentication import AuthService, hash_password, verify_password


def test_password_hash_round_trip():
    encoded = hash_password("a-strong-test-password")
    assert encoded.startswith("pbkdf2_sha256$")
    assert verify_password("a-strong-test-password", encoded)
    assert not verify_password("wrong-password", encoded)


def test_single_owner_auth_login(store):
    auth = AuthService(store)
    auth.create_user("owner1", "strong-password-123", "Owner")
    user = auth.authenticate("owner1", "strong-password-123")
    assert "Account Role" not in user
    assert "Password Hash" not in user
    assert auth.authenticate("owner1", "bad-password") is None


def test_login_lockout_after_repeated_failures(store):
    auth = AuthService(store)
    auth.create_user("lockeduser", "a-very-strong-password", "Locked User")
    for _ in range(5):
        assert auth.authenticate("lockeduser", "incorrect-password") is None
    assert auth.authenticate("lockeduser", "a-very-strong-password") is None
    record = next(row for row in auth.users() if row["Username"] == "lockeduser")
    assert record.get("Locked Until")


def test_single_owner_rejects_second_account(store):
    auth = AuthService(store)
    auth.create_user("owner1", "strong-password-123", "Owner")
    import pytest
    with pytest.raises(ValueError, match="one owner account only"):
        auth.create_user("owner2", "another-password-123", "Second")
