"""Connects your own AI assistant to Incognito. The assistant starts this program and talks to it over MCP (Model Context Protocol).

It holds nothing and decides nothing: it passes each question on to Incognito on this computer, with the key you made in Settings,
Assistant. What the assistant may do is in private/assistant.py. Only Python's own parts are used, so any Python 3.10 can run it.

Assistants speak two kinds of MCP: the one from 2026-07-28 on, where every message stands alone, and the older one that begins with
"initialize". This answers both.
"""
import json
import os
import sys
import urllib.error
import urllib.request

URL = "http://127.0.0.1:" + (os.environ.get("INCOGNITO_PORT") or "8091")
NEW = ["2026-07-28"]
OLD = ["2025-11-25", "2025-06-18", "2025-03-26", "2024-11-05"]
VERSION, INFO = "io.modelcontextprotocol/protocolVersion", "io.modelcontextprotocol/serverInfo"
ME = {"name": "incognito", "title": "Incognito", "version": "1.0"}
CAN = {"tools": {}}
_open = urllib.request.build_opener(urllib.request.ProxyHandler({})).open  # this computer is never asked through a proxy


class Wrong(Exception):
    """An error of the protocol: (code, message, data)."""


class Refused(Exception):
    """Incognito said no, or is not there: the assistant should read why."""


def ask(path, body=None):
    q = urllib.request.Request(URL + path, None if body is None else json.dumps(body).encode(),
                               {"x-assistant-key": os.environ.get("INCOGNITO_KEY", ""), "Content-Type": "application/json"})
    try:
        with _open(q, timeout=150) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        try:
            why = json.load(e).get("detail")
        except (ValueError, AttributeError):
            why = ""
        if e.code == 404:
            raise Wrong(-32602, str(why or "Unknown tool"))
        raise Refused(why if isinstance(why, str) and why else "Incognito did not accept that. Check what the tool needs.")
    except (OSError, ValueError):
        raise Refused("Incognito is not running on this computer.")


def do(method, params, new):
    if method == "initialize":
        v = params.get("protocolVersion")
        try:
            how = ask("/api/assistant/tools")["instructions"]
        except (Refused, Wrong):
            how = ""  # it may be started later
        return {"protocolVersion": v if v in OLD else OLD[0], "capabilities": CAN, "serverInfo": ME, "instructions": how}
    if method == "server/discover":
        return {"supportedVersions": NEW, "capabilities": CAN, "instructions": ask("/api/assistant/tools")["instructions"], "ttlMs": 0, "cacheScope": "private"}
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": ask("/api/assistant/tools")["tools"], **({"ttlMs": 0, "cacheScope": "private"} if new else {})}
    if method == "tools/call":
        name, args = params.get("name"), params.get("arguments")
        if not isinstance(name, str) or not isinstance(args or {}, dict):
            raise Wrong(-32602, "A tool has a name and arguments")
        try:
            text, bad = json.dumps(ask("/api/assistant", {"tool": name, "args": args or {}})["result"], ensure_ascii=False, indent=1), False
        except Refused as e:
            text, bad = str(e), True
        return {"content": [{"type": "text", "text": text}], "isError": bad}
    raise Wrong(-32601, "Method not found")


def answer(m):
    """What to say to one message, or None when nothing is to be said."""
    if not isinstance(m, dict):
        return {"jsonrpc": "2.0", "id": None, "error": {"code": -32600, "message": "Invalid request"}}
    if "id" not in m or "method" not in m:
        return None  # a notification, or an answer to something that was never asked
    out, params = {"jsonrpc": "2.0", "id": m["id"]}, m.get("params") or {}
    try:
        if not isinstance(params, dict) or not isinstance(params.get("_meta") or {}, dict):
            raise Wrong(-32602, "Invalid params")
        v = (params.get("_meta") or {}).get(VERSION)
        if v is not None and v not in NEW:
            raise Wrong(-32022, "Unsupported protocol version", {"supported": NEW, "requested": v})
        got = do(m["method"], params, v is not None)
        return {**out, "result": {"resultType": "complete", **got, "_meta": {INFO: ME}} if v is not None else got}
    except Wrong as e:
        code, text, *data = e.args
        return {**out, "error": {"code": code, "message": text, **({"data": data[0]} if data else {})}}
    except Refused as e:
        return {**out, "error": {"code": -32603, "message": str(e)}}


def main():
    for line in sys.stdin.buffer:
        if not line.strip():
            continue
        try:
            m = json.loads(line)
        except ValueError:
            got = {"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "Parse error"}}
        else:
            got = [x for x in map(answer, m) if x] if isinstance(m, list) and m else answer(m)  # several at once, as in 2025-03-26
        if got:
            sys.stdout.buffer.write(json.dumps(got, ensure_ascii=False).encode() + b"\n")
            sys.stdout.buffer.flush()


if __name__ == "__main__":
    main()
