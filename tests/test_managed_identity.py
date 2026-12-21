import asyncio
import pytest
from thingspanel_mcp.request_identity import BearerIdentityMiddleware, bearer_token
from thingspanel_mcp.api_client import ThingsPanelClient


def test_concurrent_request_identities_and_health():
    seen = []
    async def app(scope, receive, send):
        await asyncio.sleep(0)
        seen.append(bearer_token.get())
    middleware = BearerIdentityMiddleware(app)
    async def run():
        async def send(message):
            seen.append(message.get('status'))
        async def receive():
            return {'type': 'http.request'}
        await asyncio.gather(*[middleware({'type':'http','path':'/mcp','headers':[(b'authorization',f'Bearer {v}'.encode())]}, receive, send) for v in ['one','two']])
        assert set(seen) == {'one','two'}
        assert bearer_token.get() is None
        await middleware({'type':'http','path':'/mcp','headers':[]}, receive, send)
        assert 401 in seen
        await middleware({'type':'http','path':'/health','method':'GET','headers':[]}, receive, send)
        assert 200 in seen
    asyncio.run(run())


def test_managed_never_falls_back_to_configured_identity(monkeypatch):
    monkeypatch.setenv('THINGSPANEL_MANAGED_HTTP','1')
    client = ThingsPanelClient()
    async def run():
        with pytest.raises(ValueError, match='Missing request identity'):
            await client.request_api('encore','GET','/v1/models')
        context = bearer_token.set('request-token')
        try:
            with pytest.raises(ValueError, match='request identity'):
                await client.request_api('encore','GET','/v1/models',profile='admin')
        finally:
            bearer_token.reset(context)
    asyncio.run(run())
