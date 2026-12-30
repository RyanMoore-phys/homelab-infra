"""Make RomM's sign-in account, or give it the password in authorization.conf.

Run inside RomM's container by the romm role (docker exec -i romm python3 -).
Prints "made", "password set" or "unchanged"; never the password.
"""
import base64
import re
import sys

sys.path.insert(0, "/backend")
from handler.auth.base_handler import auth_handler  # noqa: E402
from handler.database import db_user_handler  # noqa: E402
from models.user import Role, User  # noqa: E402

with open("/etc/nginx/homelab/authorization.conf", encoding="ascii") as f:
    basic = re.search(r'"Basic ([^"]+)"', f.read()).group(1)
name, password = base64.b64decode(basic).decode().split(":", 1)

user = db_user_handler.get_user_by_username(name)
if user is None:
    # An administrator: RomM lets nobody else start the scan that follows an upload.
    db_user_handler.add_user(User(
        username=name, email=None, role=Role.ADMIN,
        hashed_password=auth_handler.get_password_hash(password)))
    print("made")
elif not user.enabled or not auth_handler.verify_password(password, user.hashed_password):
    db_user_handler.update_user(user.id, {
        "enabled": True, "hashed_password": auth_handler.get_password_hash(password)})
    print("password set")
else:
    print("unchanged")
