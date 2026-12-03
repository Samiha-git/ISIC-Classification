from security.auth import password_hash, verify_password


def test_password_hash_verifies_correct_password():
    encoded = password_hash("A-long-test-password!", salt="test-salt", iterations=10_000)
    assert verify_password("A-long-test-password!", encoded)


def test_password_hash_rejects_wrong_password():
    encoded = password_hash("A-long-test-password!", salt="test-salt", iterations=10_000)
    assert not verify_password("wrong-password", encoded)


def test_password_hash_rejects_malformed_hash():
    assert not verify_password("anything", "not-a-valid-hash")
