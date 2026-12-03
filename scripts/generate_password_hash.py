"""Generate a PBKDF2 password hash for ISIC_AUTH_PASSWORD_HASH."""
import sys
from pathlib import Path

# Add project root to Python path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from security.auth import password_hash

import getpass
from security.auth import password_hash

if __name__ == "__main__":
    first = getpass.getpass("New deployment password: ")
    second = getpass.getpass("Repeat password: ")
    if first != second:
        raise SystemExit("Passwords do not match.")
    print("\nSet this value as ISIC_AUTH_PASSWORD_HASH:\n")
    print(password_hash(first))
