"""Private data and credentials for the installed Windows beta."""
import hashlib
import json
import hmac
import os
from pathlib import Path
import secrets

ROOT=Path(__file__).resolve().parents[1]
INSTALLED=(ROOT/"beta.install").is_file()
DATA=(Path(os.environ["MT_BETA_DATA"]) if INSTALLED else ROOT/"data")
WORK=(DATA/"cache" if INSTALLED else ROOT/".tmp")
ITERATIONS=600000


def set_parent_key(directory,password,language):
    if len(password)<12 or len(password)>128 or language not in ("ru","en","de"):
        raise ValueError("Invalid parent password or language")
    directory.mkdir(parents=True,exist_ok=True)
    salt=secrets.token_bytes(16)
    digest=hashlib.pbkdf2_hmac("sha256",password.encode(),salt,ITERATIONS)
    with (directory/"parent.key").open("x",encoding="ascii") as f:
        f.write("pbkdf2-sha256:"+salt.hex()+":"+digest.hex())
    (directory/"beta-language").write_text(language,encoding="ascii")


def parent_matches(saved,supplied):
    if not saved or len(supplied)>128:
        return False
    if not saved.startswith("pbkdf2-sha256:"):
        return hmac.compare_digest(supplied.encode(),saved.encode())
    try:
        _,salt,digest=saved.split(":")
        result=hashlib.pbkdf2_hmac("sha256",supplied.encode(),bytes.fromhex(salt),ITERATIONS)
        return hmac.compare_digest(result,bytes.fromhex(digest))
    except ValueError:
        return False


def initial_language():
    path=DATA/"beta-language"
    return path.read_text("ascii") if INSTALLED and path.is_file() else None
