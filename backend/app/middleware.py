"""Bound incoming API bodies before form parsing can spool large files to disk."""

from fastapi import HTTPException
from starlette.responses import JSONResponse
from starlette.types import ASGIApp, Message, Receive, Scope, Send


class RequestBodyLimitMiddleware:
    def __init__(self, app: ASGIApp, upload_limit: int):
        self.app = app
        # Allow a small multipart envelope in addition to the validated file size.
        self.upload_limit = upload_limit + 64 * 1024
        self.json_limit = 1024 * 1024

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope['type'] != 'http' or not scope['path'].startswith('/api/'):
            await self.app(scope, receive, send)
            return

        limit = self.upload_limit if scope['path'].rstrip('/') == '/api/uploads' else self.json_limit
        headers = dict(scope.get('headers', []))
        content_length = headers.get(b'content-length')
        if content_length is not None:
            try:
                length = int(content_length)
                if length < 0:
                    raise ValueError
            except ValueError:
                response = JSONResponse({'detail': 'Invalid request body length'}, status_code=400)
                await response(scope, receive, send)
                return
            if length > limit:
                response = JSONResponse({'detail': 'Request body exceeds the size limit'}, status_code=413)
                await response(scope, receive, send)
                return

        received = 0

        async def bounded_receive() -> Message:
            nonlocal received
            message = await receive()
            if message['type'] == 'http.request':
                received += len(message.get('body', b''))
                if received > limit:
                    # FastAPI propagates HTTPException while reading JSON/forms.
                    raise HTTPException(413, 'Request body exceeds the size limit')
            return message

        await self.app(scope, bounded_receive, send)
