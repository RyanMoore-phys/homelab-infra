#!/usr/bin/env python3
"""The AI mode gateway (ADR-0014): the only way to the model server.

Managed by Ansible (ai role). Runs as its own user with no network at all
(PrivateNetwork): it listens on a Unix socket that only the `ai-clients`
group may open, and talks to the model server over the server's own Unix
socket. Every device reaches it over SSH, through homelab-ai-bridge, which
names the device the request came from.

It does these things, and nothing else:
* lists the models and AI mode's state (read from the switch's state file);
* asks the switch to turn AI mode on or off (a request file each, as gaming
  mode's buttons do); the switch, run by root, decides and may refuse;
* keeps each open terminal session's hold (a file it renews about every
  minute): AI mode started from a terminal ends when no session holds it;
* passes a conversation to the model and streams the answer back, with only
  the fields it allows (no server settings can be changed through it);
* writes every conversation turn to the log on the models' disk: time,
  device, user, model, the new messages, the answer, the tool calls the model
  asked for and whether the person approved them, and the token counts.

The model never runs anything here: tools run on the person's own machine,
in `ai`, and each one with side effects waits for their yes.

Protocol: one JSON line from the bridge (where the connection came from), one
JSON request line, then JSON lines back.

Usage: homelab-ai-gateway.py --env /etc/homelab-ai/gateway.env
"""
import argparse
import grp
import http.client
import json
import os
import pwd
import re
import socket
import socketserver
import struct
import sys
import threading
import time
import uuid

MODEL_NAME = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
SESSION = re.compile(r"^[a-f0-9]{8,32}$")
START_HOW = {"wait": [], "pause": ["--pause"], "now": ["--now"]}
EFFORTS = ("off", "low", "high", "xhigh")
MAX_LINE = 8 * 1024 * 1024   # one request: the whole conversation
MAX_MESSAGES = 400
UPSTREAM_TIMEOUT_S = 900
LOG_LOCK = threading.Lock()


def load_env(path):
    out = {}
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                out[key.strip()] = value.strip().strip('"')
    return out


def read_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return default


def now_iso():
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())


class UnixHTTPConnection(http.client.HTTPConnection):
    """HTTP to the model server's Unix socket."""

    def __init__(self, path, timeout):
        super().__init__("localhost", timeout=timeout)
        self.unix_path = path

    def connect(self):
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self.unix_path)
        self.sock = sock


class Gateway:
    def __init__(self, env):
        self.state_file = env["STATE_FILE"]
        self.devices_file = env["DEVICES_FILE"]
        self.request_dir = env["REQUEST_DIR"]
        self.holds_dir = env["HOLDS_DIR"]
        self.hold_grace_s = int(env.get("HOLD_GRACE_S", "150"))
        self.model_socket = env["MODEL_SOCKET"]
        self.log_dir = env["LOG_DIR"]
        self.allowed_group = env["CLIENT_GROUP"]

    # --- who is asking ------------------------------------------------------
    def peer_user(self, sock):
        """The local account on the other end of the socket, if it may use the AI."""
        creds = sock.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, struct.calcsize("3i"))
        _pid, uid, _gid = struct.unpack("3i", creds)
        try:
            account = pwd.getpwuid(uid)
            group = grp.getgrnam(self.allowed_group)
        except KeyError:
            return None, uid
        if account.pw_name in group.gr_mem or account.pw_gid == group.gr_gid:
            return account.pw_name, uid
        return None, uid

    def device(self, ssh_connection):
        """The tailnet device an SSH connection came from, by its address."""
        if not ssh_connection:
            return "this machine", ""
        source = ssh_connection.split()[0]
        devices = read_json(self.devices_file, {})
        return devices.get(source, "unknown"), source

    # --- the log ------------------------------------------------------------
    def log(self, record):
        if not os.path.isdir(self.log_dir):
            raise OSError("the log folder on the models' disk is missing (is the disk mounted?)")
        path = os.path.join(self.log_dir, time.strftime("%Y-%m.jsonl", time.gmtime()))
        line = json.dumps(record, ensure_ascii=False) + "\n"
        with LOG_LOCK:
            fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o640)
            try:
                os.write(fd, line.encode("utf-8"))
            finally:
                os.close(fd)

    # --- operations -----------------------------------------------------------
    def state(self):
        return read_json(self.state_file, {"phase": "unknown", "models": []})

    def ask_switch(self, words):
        """One request file each, named by time, so the switch reads them in order."""
        name = f"request.{time.time_ns()}.{os.getpid()}"
        tmp = os.path.join(self.request_dir, "." + name)
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(" ".join(words) + "\n")
        os.replace(tmp, os.path.join(self.request_dir, name))

    def hold(self, session, who):
        """A terminal session says it is still open."""
        os.makedirs(self.holds_dir, exist_ok=True)
        path = os.path.join(self.holds_dir, session)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"device": who["device"], "user": who["user"], "time": now_iso()}, f)
        os.replace(tmp, path)

    def fresh_holds(self):
        try:
            names = [n for n in os.listdir(self.holds_dir) if not n.endswith(".tmp")]
        except OSError:
            return 0
        limit = time.time() - self.hold_grace_s
        return sum(1 for n in names if os.path.getmtime(os.path.join(self.holds_dir, n)) >= limit)

    def stream_model(self, body, send):
        """Pass one request to the model server; relay the answer; return what it said."""
        answer, reasoning, calls, usage = [], [], {}, {}
        conn = UnixHTTPConnection(self.model_socket, UPSTREAM_TIMEOUT_S)
        try:
            conn.request("POST", "/v1/chat/completions", json.dumps(body), {"Content-Type": "application/json"})
            resp = conn.getresponse()
            if resp.status != 200:
                detail = resp.read(4000).decode("utf-8", "replace")
                raise RuntimeError(f"the model server answered {resp.status}: {detail}")
            for raw in resp:
                line = raw.decode("utf-8", "replace").strip()
                if not line.startswith("data:"):
                    continue
                data = line[5:].strip()
                if data == "[DONE]":
                    break
                try:
                    chunk = json.loads(data)
                except ValueError:
                    continue
                if chunk.get("usage"):
                    usage = chunk["usage"]
                for choice in chunk.get("choices", []):
                    delta = choice.get("delta", {})
                    out = {"type": "delta"}
                    if delta.get("reasoning_content"):
                        reasoning.append(delta["reasoning_content"])
                        out["reasoning"] = delta["reasoning_content"]
                    if delta.get("content"):
                        answer.append(delta["content"])
                        out["content"] = delta["content"]
                    for tc in delta.get("tool_calls") or []:
                        slot = calls.setdefault(tc.get("index", 0), {"id": "", "name": "", "arguments": ""})
                        slot["id"] = tc.get("id") or slot["id"]
                        fn = tc.get("function") or {}
                        slot["name"] += fn.get("name") or ""
                        slot["arguments"] += fn.get("arguments") or ""
                    if len(out) > 1:
                        send(out)
        finally:
            conn.close()
        return "".join(answer), "".join(reasoning), [calls[i] for i in sorted(calls)], usage

    def chat(self, req, send, who):
        state = self.state()
        if state.get("phase") != "serving":
            return send({"type": "error", "message": f"AI mode is not serving (it is {state.get('phase', 'off')}); "
                                                     "start it with: ai <model>"})
        messages = req.get("messages")
        if not isinstance(messages, list) or not messages or len(messages) > MAX_MESSAGES:
            return send({"type": "error", "message": "no messages, or too many"})
        if not all(isinstance(m, dict) for m in messages):
            return send({"type": "error", "message": "bad messages"})
        effort = req.get("effort") if req.get("effort") in EFFORTS else "low"
        model = state.get("model", "")
        # Only these fields reach the model server: nothing else can be set through here.
        # Thinking off must be said twice: Qwen4's template refuses reasoning_effort
        # "off" while enable_thinking is on (found 2026-12-14).
        kwargs = {"reasoning_effort": effort}
        if effort == "off":
            kwargs["enable_thinking"] = False
        body = {"model": model, "messages": messages, "stream": True,
                "stream_options": {"include_usage": True},
                "chat_template_kwargs": kwargs}
        if isinstance(req.get("tools"), list) and req["tools"]:
            body["tools"] = req["tools"]
        meta = req.get("meta") if isinstance(req.get("meta"), dict) else {}
        approvals = meta.get("approvals") if isinstance(meta.get("approvals"), list) else []
        # The messages new in this turn: everything after the last answer.
        new_from = max((i + 1 for i, m in enumerate(messages) if m.get("role") == "assistant"), default=0)
        record = {
            "time": now_iso(), "id": str(uuid.uuid4()), "op": "chat",
            "device": who["device"], "source": who["source"], "user": who["user"],
            "client_host": str(meta.get("client_host", ""))[:100], "cwd": str(meta.get("cwd", ""))[:300],
            "session": str(req.get("session", ""))[:64], "turn": req.get("turn"),
            "model": model, "effort": effort,
            "input": messages[new_from:], "approvals": approvals[:100],
        }
        started = time.time()
        try:
            answer, reasoning, calls, usage = self.stream_model(body, send)
            error = None
        except (OSError, RuntimeError, http.client.HTTPException) as err:
            answer, reasoning, calls, usage, error = "", "", [], {}, str(err)
        record.update({
            "answer": answer, "reasoning": reasoning, "tool_calls": calls,
            "tokens": {"prompt": usage.get("prompt_tokens"), "completion": usage.get("completion_tokens")},
            "seconds": round(time.time() - started, 2),
        })
        if error:
            record["error"] = error
        self.log(record)
        if error:
            return send({"type": "error", "message": error})
        return send({"type": "done", "tool_calls": calls, "usage": record["tokens"]})

    def handle(self, req, send, who):
        op = req.get("op")
        if op == "status":
            return send({"type": "status", **self.state()})
        session = str(req.get("session", ""))
        if op == "hold":
            if not SESSION.match(session):
                return send({"type": "error", "message": "bad session"})
            self.hold(session, who)
            return send({"type": "held", "sessions": self.fresh_holds()})
        if op == "release":
            if not SESSION.match(session):
                return send({"type": "error", "message": "bad session"})
            try:
                os.unlink(os.path.join(self.holds_dir, session))
            except FileNotFoundError:
                pass
            others = self.fresh_holds()
            self.log({"time": now_iso(), "id": str(uuid.uuid4()), "op": "release", "device": who["device"],
                      "source": who["source"], "user": who["user"], "session": session, "others": others})
            self.ask_switch(["release"])
            return send({"type": "released", "others": others})
        if op in ("start", "stop"):
            how = str(req.get("how", "wait"))
            held = bool(req.get("hold"))
            if op == "start":
                model = str(req.get("model", ""))
                names = {m.get("name") for m in self.state().get("models", [])}
                if not MODEL_NAME.match(model) or model not in names:
                    return send({"type": "error", "message": f"no model called '{model}' (ai list)"})
                if how not in START_HOW:
                    return send({"type": "error", "message": "how must be wait, pause or now"})
                if held:
                    if not SESSION.match(session):
                        return send({"type": "error", "message": "bad session"})
                    self.hold(session, who)  # before the switch can look for it
                words = ["on", *START_HOW[how], model] + (["held"] if held else [])
            else:
                model, words = None, ["off", "requested"]
            self.log({"time": now_iso(), "id": str(uuid.uuid4()), "op": op, "device": who["device"],
                      "source": who["source"], "user": who["user"], "model": model, "how": how,
                      "held": held, "session": session})
            self.ask_switch(words)
            return send({"type": "requested", "asked_at": time.time()})
        if op == "chat":
            return self.chat(req, send, who)
        return send({"type": "error", "message": "unknown request"})


def make_handler(gw):
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            def send(obj):
                self.wfile.write((json.dumps(obj, ensure_ascii=False) + "\n").encode("utf-8"))
                self.wfile.flush()
            try:
                user, uid = gw.peer_user(self.connection)
                if user is None:
                    return send({"type": "error", "message": f"uid {uid} may not use the AI"})
                header = json.loads(self.rfile.readline(64 * 1024) or b"{}")
                line = self.rfile.readline(MAX_LINE + 1)
                if len(line) > MAX_LINE:
                    return send({"type": "error", "message": "request too large"})
                req = json.loads(line or b"{}")
                if not isinstance(header, dict) or not isinstance(req, dict):
                    return send({"type": "error", "message": "bad request"})
                device, source = gw.device(str(header.get("ssh_connection", "")))
                gw.handle(req, send, {"user": user, "device": device, "source": source})
            except (ValueError, OSError) as err:
                try:
                    send({"type": "error", "message": f"gateway: {err}"})
                except OSError:
                    pass
            return None
    return Handler


class Server(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
    daemon_threads = True


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--env", required=True)
    args = parser.parse_args(argv)
    env = load_env(args.env)
    path = env["SOCKET"]
    if os.path.exists(path):
        os.unlink(path)
    server = Server(path, make_handler(Gateway(env)))
    os.chmod(path, 0o660)  # the ai-clients group may connect; nobody else
    server.serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main())
