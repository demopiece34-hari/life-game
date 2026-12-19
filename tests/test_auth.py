from services.auth_service import verify_single_user_password

def test_single_user_password_verification():
    assert verify_single_user_password("correct-horse","correct-horse")
    assert not verify_single_user_password("wrong","correct-horse")
    assert not verify_single_user_password("anything","")
