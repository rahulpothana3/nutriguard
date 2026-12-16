
from pathlib import Path
import getpass
import json
import lmdb

from werkzeug.security import generate_password_hash

# Use the same database path as app.py
BASE_DIR = Path(__file__).resolve().parent.parent
DATABASE_DIR = BASE_DIR / "data" / "users.lmdb"

db = lmdb.open(
    str(DATABASE_DIR),
    map_size=50 * 1024 * 1024,
    max_dbs=1
)

fullname = input("Enter admin name: ").strip()
email = input("Enter admin email: ").strip().lower()
password = getpass.getpass("Enter admin password: ")
confirm_password = getpass.getpass("Confirm admin password: ")

if not fullname or not email:
    print("Name and email are required.")

elif len(password) < 8:
    print("Password must contain at least 8 characters.")

elif password != confirm_password:
    print("Passwords do not match.")

else:
    key = ("user:" + email).encode("utf-8")

    with db.begin(write=True) as transaction:

        if transaction.get(key) is not None:
            print("An account with this email already exists.")
        else:
            admin = {
                "fullname": fullname,
                "email": email,
                "password_hash": generate_password_hash(password),
                "role": "admin"
            }

            transaction.put(
                key,
                json.dumps(admin).encode("utf-8")
            )

            print("Admin account created successfully!")

db.close()
