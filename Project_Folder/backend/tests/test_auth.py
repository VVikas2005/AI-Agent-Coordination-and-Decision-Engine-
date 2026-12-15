from backend.auth import (
    hash_password,
    normalize_username,
    public_user,
    verify_password,
)


def test_password_hash_is_salted_and_verified() -> None:
    first_hash = hash_password("strong-test-password")
    second_hash = hash_password("strong-test-password")

    assert first_hash != second_hash
    assert verify_password("strong-test-password", first_hash)
    assert not verify_password("incorrect-password", first_hash)


def test_password_verification_rejects_malformed_hash() -> None:
    assert not verify_password("password", "not-a-valid-hash")


def test_username_normalization_trims_and_ignores_case() -> None:
    assert normalize_username("  Admin  ") == "admin"


def test_public_user_does_not_expose_password_hash() -> None:
    user = {
        "_id": "user-id",
        "username": "sample",
        "role": "user",
        "password_hash": "private",
    }

    assert public_user(user) == {
        "id": "user-id",
        "username": "sample",
        "role": "user",
    }
