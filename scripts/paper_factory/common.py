"""What the free-model registry shares with the flow engine's world: JSON
files written atomically, the native site's API, and provider pauses.

The daily paper itself is a flow (flows/papers/papers.flow) run by the Coil
flow engine (`factory flow tick`); this package keeps only the registry.
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
import tempfile
import urllib.error
import urllib.request

TERMINAL = {"succeeded", "failed", "cancelled", "blocked", "lost"}


def read_json(path):
    return json.loads(Path(path).read_text())


def atomic_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix="." + path.name, dir=path.parent)
    try:
        with os.fdopen(fd, "w") as stream:
            json.dump(value, stream, indent=2, ensure_ascii=False)
            stream.write("\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(name, path)
        directory = os.open(path.parent, os.O_RDONLY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def refusal(event):
    """A journal event saying the provider refused until a person acts (an
    exhausted free quota, say), with when it would let the run retry; None for
    every other event. The pause is the provider's, not any one model's."""
    if event.get("kind") != "agent.retry" or not event.get("action"):
        return None
    return {"action": event["action"], "message": event.get("message", ""),
            "until": event["t"] / 1000 + event.get("delay_ms", 0) / 1000, "seen": event["t"] / 1000}


def free_pause(state_dir, now, flow_state=None):
    """The pause on free models in effect at `now` (seconds), or None. The
    registry (models.json) records the refusals its probes meet; the flow
    engine records those its paper runs meet, in its state's `pauses` (times in
    milliseconds) for the source that refused. Either one pauses both."""
    pauses = []
    path = Path(state_dir) / "models.json"
    pause = read_json(path).get("free_pause") if path.exists() else None
    if pause and pause["until"] > now:
        pauses.append(pause)
    if flow_state and Path(flow_state).exists():
        for p in read_json(flow_state).get("pauses", []):
            if p.get("source") == "free" and p["until"] / 1000 > now:
                pauses.append({"action": p["action"], "message": p["message"],
                               "until": p["until"] / 1000, "seen": p["seen"] / 1000})
    return max(pauses, key=lambda p: p["until"], default=None)


def pause_text(pause):
    until = dt.datetime.fromtimestamp(pause["until"], dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    return f'Free models are paused until {until}: the provider refused ({pause["action"]}): {pause["message"]}'


def later_pause(current, pause):
    """The pause that lasts longer of `current` (may be None) and `pause`."""
    return pause if not current or pause["until"] > current["until"] else current


class APIError(RuntimeError):
    def __init__(self, status, message):
        super().__init__(message)
        self.status = status


class NativeAPI:
    def __init__(self, config):
        self.home = Path(config["site_home"])
        self.base = f'http://127.0.0.1:{config["port"]}'

    def request(self, method, route, body=None):
        # Token is never logged, stored in controller state, or passed on argv.
        token = (self.home / "token").read_text().strip()
        request = urllib.request.Request(self.base + route,
            data=None if body is None else json.dumps(body).encode(), method=method,
            headers={"Authorization": "Bearer " + token, "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(request, timeout=15) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            try:
                error = json.load(exc)["error"]
                message = f'{error["code"]}: {error["message"]}'
            except (ValueError, KeyError, TypeError):
                message = f"native API HTTP {exc.code}"
            raise APIError(exc.code, message) from exc

    def reconcile(self, tag):
        # run.json is the durable creation receipt, including queued runs, even
        # when the POST reply never reached us. Read only; never synthesize it.
        matches = []
        for path in (self.home / "runs").glob("*/run.json"):
            spec = read_json(path)
            if spec.get("brief", "").splitlines()[0:1] == [tag]:
                matches.append(spec["id"])
        if len(matches) > 1:
            raise RuntimeError(f"multiple native runs for request {tag}")
        return matches[0] if matches else None
