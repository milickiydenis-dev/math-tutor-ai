"""Identify the code and built assets served by this process."""
from functools import lru_cache
from hashlib import sha256
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
VERSION = "Community Edition"
OWNER_FLOW = "guided-onboarding-v3"


@lru_cache(maxsize=1)
def identity():
    dist = ROOT/"frontend"/"dist"
    index = (dist/"index.html").read_bytes()
    entry = re.search(rb'src="(/assets/[^"]+\.js)"',index)
    if entry is None:
        raise RuntimeError("Missing compiled frontend entry")
    asset = entry[1].decode("ascii")
    bundle = (dist/asset.lstrip("/")).read_bytes()
    artifact = sha256(index+bundle)
    sources = (path for path in (ROOT/"backend").rglob("*") if path.suffix in (".py",".json"))
    for path in sorted(sources):
        artifact.update(path.relative_to(ROOT).as_posix().encode())
        artifact.update(path.read_bytes())
    return dict(version=VERSION,build=artifact.hexdigest()[:12],asset=asset,
                asset_sha256=sha256(bundle).hexdigest())

