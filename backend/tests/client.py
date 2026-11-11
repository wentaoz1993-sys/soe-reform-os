"""Real TestClient with a timer wake-up for restricted sandboxes.

Some sandboxes fail to wake the asyncio selector on socketpair writes from
another thread. A periodic timer bounds that wait; no HTTP/database behavior
is mocked or replaced. Normal environments can use TestClient directly.
"""
import asyncio
from fastapi.testclient import TestClient as StarletteTestClient


def test_loop_factory():
    loop = asyncio.new_event_loop()
    def wake():
        loop.call_later(0.01, wake)
    loop.call_soon(wake)
    return loop


class TestClient(StarletteTestClient):
    __test__ = False
    def __init__(self, app, **kwargs):
        super().__init__(app, backend_options={"loop_factory": test_loop_factory}, **kwargs)


def authenticate(client):
    from backend.seed_auth import seed_users
    with client.app.state.session_factory() as db:
        seed_users(db)
    response = client.post('/api/auth/login', json={'username': 'admin', 'password': 'demo1234'})
    assert response.status_code == 200, response.text
