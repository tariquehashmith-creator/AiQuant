"""Create local-only settings. Never print a password."""
import getpass
import hashlib
import secrets
from pathlib import Path

if __name__ == "__main__":
    if Path(".env").exists():
        raise SystemExit(".env already exists. Existing credentials were preserved.")
    password = getpass.getpass("Choose operator password (12–256 characters): ")
    if not 12 <= len(password) <= 256 or password != getpass.getpass("Repeat password: "):
        raise SystemExit("Invalid password length or mismatch")
    salt = secrets.token_hex(16)
    key = hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), 600000)
    db = secrets.token_hex(24)
    with Path(".env").open("x") as f:
        f.write(f"POSTGRES_PASSWORD={db}\nDATABASE_URL=postgresql+psycopg://quant:{db}@127.0.0.1:55432/quant\n")
        f.write(f"OPERATOR_HASH={salt}:{key.hex()}\nMODE=paper\nMODEL=fake\n")
