"""Local lab HTTP service with Redis cache-aside."""
import hashlib
import json
import logging
import os
import re
import socket
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import redis

WORKER = socket.gethostname()
CACHE = redis.Redis(
    connection_pool=redis.BlockingConnectionPool(
        host=os.getenv("REDIS_HOST", "redis"),
        port=int(os.getenv("REDIS_PORT", "6379")),
        decode_responses=True,
        max_connections=32,
        timeout=0.25,
        socket_connect_timeout=0.3,
        socket_timeout=0.3,
    )
)
TTL_SECONDS = 60


class Handler(BaseHTTPRequestHandler):
    def reply(self, status, body, cache=None):
        payload = json.dumps(body).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Worker", WORKER)
        if cache:
            self.send_header("X-Cache", cache)
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):
        if self.path == "/health":
            try:
                CACHE.ping()
            except redis.RedisError:
                self.reply(503, {"status": "redis unavailable"})
                return
            self.reply(200, {"status": "ok"})
            return

        if self.path == "/api/compute":
            digest = hashlib.pbkdf2_hmac("sha256", b"week07", b"demo", 200_000)
            self.reply(200, {"digest": digest.hex()}, "BYPASS")
            return

        match = re.fullmatch(r"/api/data/([A-Za-z0-9_-]{1,64})", self.path)
        if match is None:
            self.reply(404, {"error": "route not found"})
            return

        item_id = match.group(1)
        key = f"week07:data:{item_id}"
        cache_status = "MISS"
        try:
            value = CACHE.get(key)
        except redis.RedisError as error:
            logging.warning("Redis read failed: %s", error)
            value = None
            cache_status = "BYPASS"

        if value is not None:
            self.reply(200, json.loads(value), "HIT")
            return

        time.sleep(0.5)  # Represent an expensive read from a source of truth.
        data = {"id": item_id, "description": f"Demo record {item_id}"}
        if cache_status == "MISS":
            try:
                CACHE.set(key, json.dumps(data), ex=TTL_SECONDS)
            except redis.RedisError as error:
                logging.warning("Redis write failed: %s", error)
                cache_status = "BYPASS"

        self.reply(200, data, cache_status)

    def log_request(self, code="-", size="-"):
        if str(code) != "200":
            super().log_request(code, size)


if __name__ == "__main__":
    server = ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "8000"))), Handler)
    server.serve_forever()
