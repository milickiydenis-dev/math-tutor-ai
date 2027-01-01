"""Local credentials and deterministic tutoring for Community Edition."""
import secrets
from contextlib import asynccontextmanager


class SilentVoice:
    def issue(self, text, language):
        return None


class Manager:
    enabled = False
    voice = SilentVoice()

    def __init__(self, directory):
        key = directory / "parent.key"
        try:
            with key.open("x", encoding="ascii") as handle:
                handle.write(secrets.token_urlsafe(24))
        except FileExistsError:
            pass
        self.key = key.read_text("ascii").strip()

    @asynccontextmanager
    async def lease(self):
        # A provider failure selects the existing deterministic fallback.
        if not self.enabled:
            raise RuntimeError("Model inference is disabled")
        yield None
