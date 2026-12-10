from __future__ import annotations
import uuid

NAMESPACE = uuid.UUID("53baae20-8bc6-4e7b-94d9-4e7f46ab1d91")

def stable_id(*parts: object) -> str:
    return str(uuid.uuid5(NAMESPACE, ":".join(str(p) for p in parts)))

def new_id() -> str:
    return str(uuid.uuid4())
