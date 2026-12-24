#!/usr/bin/env python3
"""Gaming mode's buttons (ADR-0012).

Managed by Ansible (gaming role). Runs as its own unprivileged user and listens
on this machine only; `tailscale serve` publishes it to the tailnet over HTTPS.

A request must carry the token (compared in constant time) and, when it comes
from a browser, one of the Grafana page's own origins (its HTTPS tailnet address
and its lab address: the same Grafana, two ways in). The service can do one thing:
write one of the four words below into its request file. A root unit on this machine
(homelab-gaming) decides and acts, refusing for instance while a research
campaign stage runs. The service then reads gaming mode's metrics to tell the
person who pressed the button what happened.

Usage: homelab-gaming-control.py --env /etc/homelab-gaming/control.env
"""
import argparse
import hmac
import json
import os
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

# "start-keep" leaves the running research jobs running; "pause" pauses them later.
ACTIONS = {"start": "on", "start-keep": "keep", "pause": "pause", "stop": "off"}
STARTS = ("start", "start-keep")
MIN_INTERVAL_S = 10
WAIT_S = 120
REFUSAL = 'homelab_gaming_refusal_info{reason="'
KEEP_REFUSAL = 'homelab_gaming_keep_refusal_info{reason="'


def load_env(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                out[key.strip()] = value.strip()
    return out


def read_metrics(path):
    """The gaming mode metrics file, as {series: value}."""
    out = {}
    try:
        with open(path, encoding="utf-8") as f:
            for line in f:
                if line.startswith("#") or not line.strip():
                    continue
                series, _, value = line.rstrip("\n").rpartition(" ")
                out[series] = value
    except OSError:
        pass
    return out


def refusal_reason(metrics, prefix=REFUSAL):
    for series in metrics:
        if series.startswith(prefix):
            return series[len(prefix):-2].replace('\\"', '"').replace("\\\\", "\\")
    return "see /var/log/homelab-gaming.log on the gaming machine"


class Control:
    def __init__(self, token, origins, request_file, metrics_file, log_path):
        if len(token) < 32:
            raise SystemExit("the token must be at least 32 characters")
        self.token = token
        self.origins = {o.strip().rstrip("/") for o in origins if o.strip()}
        self.request_file, self.metrics_file, self.log_path = request_file, metrics_file, log_path
        self.lock = threading.Lock()
        self.busy = False
        self.last = 0.0

    def log(self, **fields):
        fields = dict(time=time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), **fields)
        with open(self.log_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(fields) + "\n")

    def act(self, action):
        """Ask the gaming switch for one thing, then wait for the outcome in the metrics."""
        asked = time.time()
        if action == "pause" and read_metrics(self.metrics_file).get("homelab_gaming_keeping") != "1":
            return 409, {"ok": False, "error": "No running jobs to pause: gaming is off, or they are paused already."}
        tmp = self.request_file + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(ACTIONS[action] + "\n")
        os.replace(tmp, self.request_file)  # the watcher only ever sees a complete file
        while time.time() < asked + WAIT_S:
            time.sleep(2)
            if os.path.exists(self.request_file):
                continue  # not picked up yet
            metrics = read_metrics(self.metrics_file)
            refused_at = float(metrics.get("homelab_gaming_last_refusal_timestamp_seconds", "0") or 0)
            active, keeping = metrics.get("homelab_gaming_active"), metrics.get("homelab_gaming_keeping")
            if action in STARTS and refused_at >= asked - 1:
                return 409, {"ok": False, "error": "Not started: " + refusal_reason(metrics)}
            if action in STARTS and active == "1":
                how = ""
                if action == "start-keep":
                    how = " The research jobs keep running." if keeping == "1" else (
                        " The research jobs were paused after all: " + refusal_reason(metrics, KEEP_REFUSAL) + ".")
                return 200, {"ok": True, "message": "Gaming is on. In Moonlight: main, then Games." + how}
            if action == "pause" and keeping == "0":
                return 200, {"ok": True, "message": "The research jobs are paused. The game goes on."}
            if action == "stop" and active == "0":
                return 200, {"ok": True, "message": "Gaming stopped. Paused research jobs are resuming."}
        return 202, {"ok": True, "message": "Still working on it; this page shows the result in a minute."}


def make_handler(control):
    class Handler(BaseHTTPRequestHandler):
        server_version = "homelab-gaming-control"

        def _send(self, code, body):
            data = json.dumps(body).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Cache-Control", "no-store")
            origin = self.headers.get("Origin", "").rstrip("/")
            if origin in control.origins:
                self.send_header("Access-Control-Allow-Origin", origin)
                self.send_header("Vary", "Origin")
            self.end_headers()
            self.wfile.write(data)

        def log_message(self, *args):  # the audit log replaces the default stderr lines
            pass

        def _refuse(self, code, why, action=None):
            control.log(event="refused", action=action, why=why, origin=self.headers.get("Origin"))
            self._send(code, {"ok": False, "error": why})

        def do_OPTIONS(self):  # noqa: N802 (the method name is the HTTP verb)
            origin = self.headers.get("Origin", "").rstrip("/")
            if origin not in control.origins:
                return self._refuse(403, "origin not allowed")
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", origin)
            self.send_header("Access-Control-Allow-Methods", "POST")
            self.send_header("Access-Control-Allow-Headers", "Content-Type, X-Gaming-Token")
            self.send_header("Access-Control-Max-Age", "600")
            self.send_header("Vary", "Origin")
            self.end_headers()
            return None

        def do_GET(self):  # noqa: N802
            if self.path == "/health":
                return self._send(200, {"ok": True})
            return self._send(404, {"ok": False, "error": "not found"})

        def do_POST(self):  # noqa: N802
            length = int(self.headers.get("Content-Length") or 0)
            if length:
                self.rfile.read(min(length, 4096))
            parts = self.path.strip("/").split("/")
            action = parts[1] if len(parts) == 2 and parts[0] == "gaming" else None
            origin = self.headers.get("Origin")
            if origin is not None and origin.rstrip("/") not in control.origins:
                return self._refuse(403, "origin not allowed", action)
            if not hmac.compare_digest(self.headers.get("X-Gaming-Token", ""), control.token):
                return self._refuse(401, "missing or wrong token", action)
            if action not in ACTIONS:
                return self._refuse(404, "unknown action", action)
            with control.lock:
                if control.busy:
                    return self._refuse(409, "the last request is still running", action)
                if time.time() - control.last < MIN_INTERVAL_S:
                    return self._refuse(429, f"wait {MIN_INTERVAL_S} s between presses", action)
                control.busy, control.last = True, time.time()
            control.log(event="accepted", action=action, origin=origin)
            try:
                code, answer = control.act(action)
            except OSError as err:
                code, answer = 500, {"ok": False, "error": f"could not ask the gaming switch: {err.strerror}"}
            finally:
                with control.lock:
                    control.busy = False
            control.log(event="answered", action=action, code=code, answer=answer)
            return self._send(code, answer)

    return Handler


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env", required=True)
    args = parser.parse_args(argv)
    env = load_env(args.env)
    with open(env["TOKEN_FILE"], encoding="utf-8") as f:
        token = f.read().strip()
    control = Control(token, env["ORIGINS"].split(","), env["REQUEST_FILE"], env["METRICS_FILE"], env["LOG_FILE"])
    server = ThreadingHTTPServer(("127.0.0.1", int(env["PORT"])), make_handler(control))
    control.log(event="listening", port=int(env["PORT"]))
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
