from channels.security.websocket import AllowedHostsOriginValidator


class NativeAwareOriginValidator:
    """Allow native clients without Origin; validate browser Origins normally."""

    def __init__(self, app):
        self.app = app
        self.browser_validator = AllowedHostsOriginValidator(app)

    async def __call__(self, scope, receive, send):
        if any(name.lower() == b"origin" for name, _ in scope.get("headers", [])):
            return await self.browser_validator(scope, receive, send)
        return await self.app(scope, receive, send)
