"""Resumable public GET requests, with optional local signing and no trading endpoints."""
from __future__ import annotations

import gzip
import http.client
import base64
import json
import os
import random
import shutil
import subprocess
import threading
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

BASE_URL = "https://external-api-read.kalshi.com/trade-api/v2"


def now():
    return datetime.now(timezone.utc).isoformat()


def epoch(value):
    return datetime.fromisoformat(value.replace("Z", "+00:00")).timestamp() if value else None


def read_json(path):
    with (gzip.open if str(path).endswith(".gz") else open)(path, "rt") as f:
        return json.load(f)


def write_json(path, obj):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with (gzip.open if path.suffix == ".gz" else open)(tmp, "wt") as f:
        json.dump(obj, f, separators=(",", ":"), ensure_ascii=False)
        f.write("\n")
    tmp.replace(path)


class Client:
    def __init__(self, rps=10, reserve_gb=3, auth_env=None):
        if rps <= 0:
            raise ValueError("rps must be positive")
        self.interval = 1 / rps
        self.minimum_interval = self.interval
        self.reserve = reserve_gb * 1e9
        self.lock = threading.Lock()
        self.next_request = 0
        self.requests = self.retries = 0
        self.successes = 0
        self.auth = None
        if auth_env:
            config = {}
            auth_env = Path(auth_env).resolve()
            for line in auth_env.read_text().splitlines():
                key, sep, value = line.partition("=")
                if sep and key.strip() in ("KALSHI_API_KEY_ID", "KALSHI_PRIVATE_KEY_PATH"):
                    config[key.strip()] = value.strip().strip("\"'")
            for key in ("KALSHI_API_KEY_ID", "KALSHI_PRIVATE_KEY_PATH"):
                if key in os.environ:
                    config[key] = os.environ[key]
            key_path = Path(config["KALSHI_PRIVATE_KEY_PATH"]).expanduser()
            if not key_path.is_absolute():
                key_path = auth_env.parent / key_path
            if not key_path.is_file():
                raise ValueError("Configured signing key is missing")
            self.auth = (config["KALSHI_API_KEY_ID"], str(key_path))

    def headers(self, endpoint):
        headers = {"User-Agent": "cbb-history-research/1.0"}
        if self.auth:
            timestamp = str(int(time.time()*1000))
            message = (timestamp + "GET/trade-api/v2" + endpoint).encode()
            signature = subprocess.run(["openssl", "dgst", "-sha256", "-sign", self.auth[1],
                "-sigopt", "rsa_padding_mode:pss", "-sigopt", "rsa_pss_saltlen:digest"],
                input=message, capture_output=True, check=True).stdout
            headers.update({"KALSHI-ACCESS-KEY":self.auth[0],"KALSHI-ACCESS-TIMESTAMP":timestamp,
                            "KALSHI-ACCESS-SIGNATURE":base64.b64encode(signature).decode()})
        return headers

    def get(self, endpoint, params=None):
        if not endpoint.startswith(("/series", "/events", "/markets", "/historical/")):
            raise ValueError("Only public market-data endpoints are supported")
        url = BASE_URL + endpoint + ("?" + urlencode(params) if params else "")
        for attempt in range(8):
            with self.lock:
                delay = max(0, self.next_request - time.monotonic())
                self.next_request = max(time.monotonic(), self.next_request) + self.interval
                self.requests += 1
            time.sleep(delay)
            retry_after = 0
            try:
                req = Request(url, headers=self.headers(endpoint))
                with urlopen(req, timeout=45) as response:
                    obj = json.load(response)
                if not isinstance(obj, dict):
                    raise ValueError("Expected a JSON object")
                with self.lock:
                    self.successes += 1
                    if self.successes >= 100:
                        self.interval = max(self.minimum_interval,self.interval*0.85)
                        self.successes = 0
                return obj
            except HTTPError as e:
                if e.code not in (408, 429, 500, 502, 503, 504) or attempt == 7:
                    raise
                try:
                    retry_after = min(60, float(e.headers.get("Retry-After", 0)))
                except ValueError:
                    pass
                if e.code == 429:
                    with self.lock:
                        self.successes = 0
                        self.interval = min(1, self.interval * 1.2)
                        self.next_request = max(self.next_request, time.monotonic() + 2)
            except (URLError, TimeoutError, ConnectionError, http.client.HTTPException):
                if attempt == 7:
                    raise
            with self.lock:
                self.retries += 1
            time.sleep(max(retry_after, min(30, 2 ** attempt)) + random.random() / 4)
        raise RuntimeError("Retries exhausted")

    def cached(self, path, endpoint, params=None):
        path = Path(path)
        request = {"base_url": BASE_URL, "endpoint": endpoint, "params": params or {}}
        if path.exists():
            obj = read_json(path)
            if obj["request"] != request:
                raise ValueError(f"Cached request does not match: {path}")
            return obj
        path.parent.mkdir(parents=True, exist_ok=True)
        if shutil.disk_usage(path.parent).free < self.reserve:
            raise RuntimeError("Disk reserve reached; download can be resumed after freeing space")
        obj = {"request": request, "fetched_at": now(), "response": self.get(endpoint, params)}
        write_json(path, obj)
        return obj

    def pages(self, directory, endpoint, params, field):
        cursor, seen, page = "", set(), 0
        while True:
            query = dict(params)
            if cursor:
                query["cursor"] = cursor
            env = self.cached(Path(directory) / f"{page:06d}.json.gz", endpoint, query)
            payload = env["response"]
            if not isinstance(payload.get(field), list) or "cursor" not in payload:
                raise ValueError(f"Invalid paginated response from {endpoint}")
            yield env
            cursor = payload["cursor"] or ""
            if not cursor:
                return
            if cursor in seen:
                raise ValueError(f"Repeated cursor from {endpoint}")
            seen.add(cursor)
            page += 1
