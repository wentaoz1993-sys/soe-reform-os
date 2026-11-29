"""Real ASGI client. A periodic wake keeps restricted sandboxes from stalling the loop."""

import asyncio

from fastapi.testclient import TestClient as StarletteTestClient


def _loop_factory():
    loop = asyncio.new_event_loop()

    def wake():
        loop.call_later(0.01, wake)

    loop.call_soon(wake)
    return loop


class TestClient(StarletteTestClient):
    __test__ = False

    def __init__(self, app, **kwargs):
        super().__init__(app, backend_options={"loop_factory": _loop_factory}, **kwargs)
