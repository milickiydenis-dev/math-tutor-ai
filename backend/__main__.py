import webbrowser

import uvicorn

from .main import app


class DesktopServer(uvicorn.Server):
    async def startup(self, sockets=None):
        await super().startup(sockets)
        if self.started:
            webbrowser.open("http://127.0.0.1:8765/")


if __name__ == "__main__":
    DesktopServer(uvicorn.Config(app, host="127.0.0.1", port=8765)).run()

