"""Pure ASGI (no Bokeh) reproduction of issue #18389 against current develop code."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from starlette.routing import Mount

import streamlit as st


async def subprotocol_echo_asgi(scope, receive, send):
    if scope["type"] == "http":
        body = b"ok"
        await send(
            {
                "type": "http.response.start",
                "status": 200,
                "headers": [(b"content-type", b"text/plain")],
            }
        )
        await send({"type": "http.response.body", "body": body})
        return
    if scope["type"] == "websocket":
        event = await receive()
        assert event["type"] == "websocket.connect"
        subprotocols = scope.get("subprotocols", [])
        if len(subprotocols) != 2 or subprotocols[0] != "bokeh":
            # Same check as BokehASGI._websocket
            await send({"type": "websocket.close", "code": 1002})
            return
        await send({"type": "websocket.accept", "subprotocol": "bokeh"})
        await send({"type": "websocket.send", "text": json.dumps(subprotocols)})
        await send({"type": "websocket.close", "code": 1000})


app = st.App(
    Path(__file__).parent / "page.py",
    routes=[Mount("/sub", app=subprotocol_echo_asgi)],
)

if __name__ == "__main__":
    port = int(os.environ.get("REPRO_PORT", "8531"))
    if "--uvicorn" in sys.argv:
        import uvicorn

        uvicorn.run(app, host="localhost", port=port)
    else:
        app.run(
            config={
                "server.port": port,
                "server.headless": True,
                "global.developmentMode": False,
            }
        )
