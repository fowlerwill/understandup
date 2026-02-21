"""Simple Fernet encryption for storing secrets (API keys, tokens) in the database."""

from pathlib import Path

from cryptography.fernet import Fernet

_KEY_FILE = Path(__file__).parent.parent / ".secret.key"


def _get_or_create_key() -> bytes:
    """Load the encryption key from disk, or generate and save a new one.

    The key file is stored alongside the database and should be kept out of
    version control (it's in .gitignore).
    """
    if _KEY_FILE.exists():
        return _KEY_FILE.read_bytes()
    key = Fernet.generate_key()
    _KEY_FILE.write_bytes(key)
    return key


def get_fernet() -> Fernet:
    """Return a Fernet instance using the local encryption key."""
    return Fernet(_get_or_create_key())


def encrypt(plaintext: str) -> str:
    """Encrypt a plaintext string and return the ciphertext as a string.

    Args:
        plaintext: The value to encrypt (e.g. a GitHub PAT).

    Returns:
        The encrypted value, base64-encoded and safe to store in the database.
    """
    f = get_fernet()
    return f.encrypt(plaintext.encode()).decode()


def decrypt(ciphertext: str) -> str:
    """Decrypt a ciphertext string back to plaintext.

    Args:
        ciphertext: A previously encrypted value from the database.

    Returns:
        The original plaintext string.
    """
    f = get_fernet()
    return f.decrypt(ciphertext.encode()).decode()
