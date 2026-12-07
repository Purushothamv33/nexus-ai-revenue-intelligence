import pytest

from app.config import validate_jwt_secret
from app.security import hash_password, verify_password


@pytest.mark.parametrize(
    "secret",
    ["", "dev-only-change-me", "replace-with-a-long-random-string-value-here", "short"],
)
def test_weak_or_placeholder_jwt_secrets_are_refused(secret):
    with pytest.raises(ValueError):
        validate_jwt_secret(secret)


def test_strong_jwt_secret_is_accepted():
    validate_jwt_secret("k7Qx2mP9vL4nR8tY1wE6zB3cH5jD0sA7gF2u")


def test_password_hash_round_trip():
    stored = hash_password("correct horse battery")

    assert verify_password("correct horse battery", stored)
    assert not verify_password("wrong password", stored)
    assert not verify_password("anything", "not-a-valid-hash")
