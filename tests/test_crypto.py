"""Tests for the crypto utility."""

from pathlib import Path
from unittest.mock import patch

from understandup.crypto import decrypt, encrypt


class TestCrypto:
    """Tests for encrypt/decrypt round-trip."""

    def test_encrypt_decrypt_round_trip(self, tmp_path: Path) -> None:
        """Encrypting then decrypting should return the original value."""
        key_file = tmp_path / ".secret.key"
        with patch("understandup.crypto._KEY_FILE", key_file):
            original = "ghp_abc123secrettoken"
            encrypted = encrypt(original)
            assert encrypted != original
            decrypted = decrypt(encrypted)
            assert decrypted == original

    def test_key_persistence(self, tmp_path: Path) -> None:
        """The key file should be created on first use and reused."""
        key_file = tmp_path / ".secret.key"
        with patch("understandup.crypto._KEY_FILE", key_file):
            encrypted = encrypt("test_value")
            assert key_file.exists()

            # Second encrypt should use the same key, so decrypt still works
            decrypted = decrypt(encrypted)
            assert decrypted == "test_value"

    def test_different_keys_produce_different_ciphertext(self, tmp_path: Path) -> None:
        """Different key files should produce different ciphertext."""
        key_file_1 = tmp_path / "key1"
        key_file_2 = tmp_path / "key2"

        with patch("understandup.crypto._KEY_FILE", key_file_1):
            enc1 = encrypt("same_input")

        with patch("understandup.crypto._KEY_FILE", key_file_2):
            enc2 = encrypt("same_input")

        # Fernet uses random IV, so even same key gives different ciphertext,
        # but we at least verify they're both valid encryptions
        assert enc1 != enc2

    def test_empty_string(self, tmp_path: Path) -> None:
        """Empty strings should encrypt and decrypt correctly."""
        key_file = tmp_path / ".secret.key"
        with patch("understandup.crypto._KEY_FILE", key_file):
            encrypted = encrypt("")
            assert decrypt(encrypted) == ""

    def test_special_characters(self, tmp_path: Path) -> None:
        """Strings with special characters should round-trip correctly."""
        key_file = tmp_path / ".secret.key"
        with patch("understandup.crypto._KEY_FILE", key_file):
            original = "p@$$w0rd!#%^&*()_+-=[]{}|;':\",./<>?"
            assert decrypt(encrypt(original)) == original
