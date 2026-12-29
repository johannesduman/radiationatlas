"""Routes with blocking database access must not run on the event loop."""

import inspect

from app.api.v1 import chat_router, router
from app.api.v1.deps import get_repository


def test_repository_routes_are_sync():
    routes = [
        r for r in router.router.routes
        if getattr(r, "dependant", None) and any(d.call is get_repository for d in r.dependant.dependencies)
    ]
    assert routes
    assert [r.path for r in routes if inspect.iscoroutinefunction(r.endpoint)] == []


def test_chat_read_routes_are_sync():
    assert not inspect.iscoroutinefunction(chat_router.chat_status)
    assert not inspect.iscoroutinefunction(chat_router.get_chat_session)
