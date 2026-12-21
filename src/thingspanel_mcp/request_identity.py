"""Per-request identity for the platform-managed HTTP deployment."""
from contextvars import ContextVar
from importlib.metadata import version

bearer_token: ContextVar[str | None] = ContextVar('mcp_bearer_token', default=None)


class BearerIdentityMiddleware:
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        if scope.get('path') == '/health' and scope.get('method') == 'GET':
            await send({'type': 'http.response.start', 'status': 200, 'headers': [(b'content-type', b'application/json')]})
            await send({'type': 'http.response.body', 'body': ('{"version":"' + version('thingspanel-mcp') + '"}').encode()})
            return
        headers = dict(scope.get('headers', []))
        value = headers.get(b'authorization', b'').decode('latin-1')
        scheme, _, token = value.partition(' ')
        if scheme.lower() != 'bearer' or not token.strip():
            await send({'type': 'http.response.start', 'status': 401, 'headers': [(b'www-authenticate', b'Bearer')]})
            await send({'type': 'http.response.body', 'body': b'Authentication required'})
            return
        context = bearer_token.set(token.strip())
        try:
            await self.app(scope, receive, send)
        finally:
            bearer_token.reset(context)
