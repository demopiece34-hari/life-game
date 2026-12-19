from __future__ import annotations
import hmac

def verify_single_user_password(supplied: str, expected: str) -> bool:
    if not expected:
        return False
    return hmac.compare_digest(str(supplied),str(expected))
