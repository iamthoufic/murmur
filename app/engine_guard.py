"""Runs GPT-SoVITS's api_v2.py for Murmur, on every system, with two protections it lacks on its own.

1. A key. api_v2.py answers anyone who can reach its port, and some of its commands load any file
   from disk (a weights file can run code when loaded). A web page could send it such requests
   blindly. Here every request must carry the random key Murmur made for this run in the
   X-Murmur-Key header, and a Host of 127.0.0.1. Browsers can't add that header to a request to
   another site without asking first, and nothing here agrees, so web pages are shut out.
2. A lifeline (macOS and Linux; Windows uses a job object instead). Murmur holds this process's stdin open. When Murmur exits for any reason, even a
   crash, the pipe closes, the read below returns, and the engine stops, freeing the graphics card.
"""
import hmac
import os
import runpy
import sys
import threading

KEY = os.environ.pop("MURMUR_ENGINE_KEY", "").encode()


def watch():
    try:
        while sys.stdin.buffer.read(1024):
            pass
    finally:
        os._exit(0)


def guarded(app, port):
    hosts = {f"127.0.0.1:{port}".encode()}

    async def gate(scope, receive, send):
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            if not KEY or headers.get(b"host") not in hosts or not hmac.compare_digest(headers.get(b"x-murmur-key", b""), KEY):
                await send({"type": "http.response.start", "status": 403, "headers": [(b"content-type", b"text/plain")]})
                await send({"type": "http.response.body", "body": b"Forbidden"})
                return
        elif scope["type"] == "websocket":
            return
        await app(scope, receive, send)
    return gate


def main():
    import uvicorn
    real = uvicorn.run

    def run(app=None, *args, **kwargs):
        port = kwargs.get("port") or (args[1] if len(args) > 1 else 8000)
        return real(guarded(app, port), *args, **kwargs)
    uvicorn.run = run
    if os.environ.pop("MURMUR_LIFELINE", ""):  # macOS and Linux; on Windows a blocked read on stdin stalls start-up, and a job object does this job
        threading.Thread(target=watch, daemon=True).start()
    sys.argv = sys.argv[1:]                     # api_v2.py and its own arguments
    sys.path.insert(0, os.getcwd())
    runpy.run_path(sys.argv[0], run_name="__main__")


main()
