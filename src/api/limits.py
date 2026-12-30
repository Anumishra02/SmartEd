"""Bound request bodies before JSON parsing or multipart upload spooling."""
from starlette.responses import JSONResponse


class RequestBodyLimit:
    def __init__(self, app, *, image_limit: int):
        self.app = app
        self.image_limit = image_limit

    async def __call__(self, scope, receive, send):
        if (scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH", "DELETE"}
                or not scope["path"].startswith("/api/")):
            return await self.app(scope, receive, send)
        limit = 65536 + (self.image_limit if scope["path"] == "/api/tutor/image" else 0)
        length = next((v for k, v in scope["headers"] if k == b"content-length"), None)
        if length is not None and (not length.isdigit() or len(length) > 15):
            return await JSONResponse({"detail": "Invalid request length."}, 400)(scope, receive, send)
        if length is not None and int(length) > limit:
            return await JSONResponse({"detail": "Request body is too large."}, 413)(scope, receive, send)
        buffered = bytearray()
        while True:
            message = await receive()
            if message["type"] == "http.disconnect":
                return
            chunk = message.get("body", b"")
            if len(buffered) + len(chunk) > limit:
                return await JSONResponse({"detail": "Request body is too large."}, 413)(scope, receive, send)
            buffered.extend(chunk)
            if not message.get("more_body", False):
                break
        body = bytes(buffered)

        async def replay():
            nonlocal body
            if body is not None:
                current, body = body, None
                return {"type": "http.request", "body": current, "more_body": False}
            return await receive()

        return await self.app(scope, replay, send)
