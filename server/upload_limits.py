
from starlette.responses import JSONResponse


class UploadBodyLimit:

    def __init__(self, app, max_bytes):

        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):

        if (
            scope["type"] != "http"
            or scope.get("method") != "POST"
            or scope.get("path") != "/api/upload"
        ):
            await self.app(scope, receive, send)
            return

        body = bytearray()

        while True:

            message = await receive()

            if message["type"] == "http.disconnect":
                return

            chunk = message.get("body", b"")

            if len(body) + len(chunk) > self.max_bytes:

                response = JSONResponse(
                    {"detail": "Request body too large"},
                    status_code=413
                )

                await response(scope, receive, send)
                return

            body.extend(chunk)

            if not message.get("more_body", False):
                break

        payload = bytes(body)
        del body

        sent = False

        async def replay_receive():

            nonlocal sent, payload

            if not sent:

                sent = True

                data = payload
                payload = b""

                return {
                    "type": "http.request",
                    "body": data,
                    "more_body": False
                }

            return await receive()

        await self.app(scope, replay_receive, send)
