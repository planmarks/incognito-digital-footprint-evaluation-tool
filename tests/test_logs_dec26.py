"""What the logs of the test scans of 26 December 2026 showed: refused searches, a stopped scan, and problems that were none."""
import json
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest
from test_incognito import clean, me  # noqa: F401
from test_private import c  # noqa: F401

from app import check, netguard, search, watch
from private import assistant, log
from private import incognito as inc

PAGE = {"on": "unknown", "title": "T", "quote": "q", "where": "text", "also": [], "date": "", "gone": False, "why": ""}


def search_with(c, monkeypatch, answers, keys):  # noqa: F811
    """Runs the page searches. answers: {engine: what it says to its nth search, or "" when it finds something}"""
    me(c)
    monkeypatch.setattr(inc, "PAUSE", 0)
    assert c.post("/api/incognito/settings", json={"pages": {"region": "ee-et", "paid_first": True}, "search_keys": keys}).status_code == 200
    asked = []

    def call(path, body, seconds=180):
        if path != "/mentions":
            return {"results": []} if path in ("/news", "/podcasts") else PAGE
        eng = body.get("service", "duckduckgo")
        asked.append((eng, body["query"]))
        if no := answers.get(eng, lambda n: "")(sum(e == eng for e, _ in asked)):
            raise inc.files.Bad(no)
        return {"results": [{"url": f"https://{eng}.ee/{len(asked)}", "title": "x", "text": ""}]}
    monkeypatch.setattr(inc, "call", call)
    inc._all(["mentions"])
    return asked, inc.load()["results"]["mentions"]


def test_a_refused_search_goes_to_the_next_engine(c, clean, monkeypatch):  # noqa: F811
    asked, m = search_with(c, monkeypatch, {"serper": lambda n: "Serper refused the search (400)."}, {"serper": "k1", "tavily": "k2"})
    of = lambda e: [q for x, q in asked if x == e]  # noqa: E731
    assert len(of("serper")) == 2 and not of("duckduckgo")  # twice in a row is enough
    assert set(of("serper")) <= set(of("tavily")) and len(of("tavily")) == len(set(q for _, q in asked)) > 3  # and no search is lost
    assert m["moved"] == ["Serper refused the search (400). Tavily did the rest."] and not any(x.get("error") for x in m["items"]) and not m["late"]


def test_one_bad_moment_does_not_cost_the_engine(c, clean, monkeypatch):  # noqa: F811
    asked, m = search_with(c, monkeypatch, {"serper": lambda n: "Serper did not answer." if n % 2 else ""}, {"serper": "k1"})
    serper, duck = ([q for e, q in asked if e == x] for x in ("serper", "duckduckgo"))
    assert m["moved"] == [] and set(serper) == {q for _, q in asked} and len(duck) == (len(serper) + 1) // 2


def test_a_paid_engine_is_not_asked_the_same_twice(c, clean, monkeypatch):  # noqa: F811
    asked, m = search_with(c, monkeypatch, {}, {"serper": "k1"})
    assert {e for e, _ in asked} == {"serper"} and len(asked) == len(set(asked)) and not m["left"]


def test_when_every_engine_says_no(c, clean, monkeypatch):  # noqa: F811
    asked, m = search_with(c, monkeypatch, {"serper": lambda n: "Serper says its limit is used up.", "duckduckgo": lambda n: "DuckDuckGo asks for a human check now."}, {"serper": "k1"})
    assert "human check" in m["late"] and m["left"] and sum(e == "serper" for e, _ in asked) == 1


@pytest.mark.parametrize("status, body, says", [
    (400, {"message": "Not enough credits", "statusCode": 400}, "Serper says its limit is used up."), (400, {"message": "Query pattern  not allowed"}, "Serper refused the search (Query pattern not allowed)."),
    (400, "<html>", "Serper refused the search (400)."), (403, {"message": "Unauthorized."}, "Serper did not accept the key."), (500, {}, "Serper did not answer."),
    (432, {"detail": {"error": "This request exceeds your plan's set usage limit"}}, "Serper says its limit is used up.")])
def test_the_reason_of_a_refusal(monkeypatch, status, body, says):
    class Site(BaseHTTPRequestHandler):
        def do_POST(self):
            self.rfile.read(int(self.headers["content-length"]))
            self.send_response(status)
            raw = (body if isinstance(body, str) else json.dumps(body)).encode()
            self.send_header("content-type", "text/html" if isinstance(body, str) else "application/json")
            self.send_header("content-length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def log_message(self, *a):
            pass
    server = HTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    import httpcore
    real = httpcore.ConnectionPool()

    class Pool:
        def stream(self, method, url, headers, content, extensions):
            return real.stream(method, f"http://127.0.0.1:{server.server_port}/", headers=headers, content=content, extensions=extensions)
    monkeypatch.setattr(netguard, "_pool", Pool())
    monkeypatch.setattr(check.time, "sleep", lambda s: None)
    with pytest.raises(check.HTTPException) as e:
        check.mentions(check.Query(query="kim", service="serper", key="k"))
    server.shutdown()
    assert e.value.detail == says
    assert "credits" not in json.dumps(list(watch._rows)[-1])  # the log of requests still notes no content
    assert search.CALLS["serper"]


def test_a_stopped_username_is_not_done(c, clean, monkeypatch):  # noqa: F811
    me(c, usernames=["one", "two"], social={})
    real, asked = inc.call, []

    def call(path, body, seconds=180):
        asked.append((path, body.get("username")))
        if path == "/tools":
            return {"sherlock": True, "maigret": True}
        if path == "/username":
            return {"sites": [{"site": "GitHub", "url": "https://github.com/" + body["username"], "found": True}], "by_hand": []}
        if path == "/sherlock":
            return {"checked": 400, "sites": []}
        if path == "/maigret" and stop:
            inc._run["stop"] = True
            raise inc.files.Bad("The scan was stopped.")
        return {"sites": []}
    monkeypatch.setattr(inc, "call", call)
    token = inc._depth.set("deep")
    try:
        first = inc._due("usernames", ["one", "two"])[0]
        stop = True
        got = inc._usernames(["one", "two"])
        assert set(got["left"]) == {"one", "two"}  # the one that was cut short too
        row, = got["items"]
        assert row["username"] == first and row["errors"] == [] and "cut" not in row and row["sites"][0]["site"] == "GitHub"  # what was found stays
        saved = inc.load()["results"]["usernames"]
        assert set(saved["left"]) == {"one", "two"} and "cut" not in json.dumps(saved)
        stop, inc._run["stop"] = False, False
        got = inc._usernames(["one", "two"])
        assert not got.get("left") and len(got["items"]) == 2 and asked.count(("/maigret", first)) == 2
    finally:
        inc._run["stop"] = False
        inc._depth.reset(token)
    assert real


def test_a_stopped_email_is_not_done(c, clean, monkeypatch):  # noqa: F811
    def call(path, body, seconds=180):
        if path == "/tools":
            return {"userscanner": True, "holehe": True}
        if path == "/email-accounts":
            return {"accounts": []}
        inc._run["stop"] = True
        raise inc.files.Bad("The scan was stopped.")
    monkeypatch.setattr(inc, "call", call)
    token = inc._depth.set("deep")
    try:
        got = inc._accounts(["a@b.ee", "c@d.ee"])
        assert got["left"] == ["a@b.ee", "c@d.ee"] and [x["error"] for x in got["items"]] == [""]
    finally:
        inc._run["stop"] = False
        inc._depth.reset(token)


@pytest.fixture()
def programs(monkeypatch):
    import subprocess
    real = subprocess.Popen
    monkeypatch.setattr(subprocess, "Popen", lambda cmd, **k: real(cmd, **{**k, "env": None}))
    before = watch._n
    return lambda: [log._sort(x, [])[1] for x in watch._rows if x["n"] > before]


def test_programs_that_are_no_problem(programs, tmp_path):
    (tmp_path / "r.csv").write_text("x")
    done = lambda said: any(tmp_path.glob("*.csv"))  # noqa: E731
    check._run([sys.executable, "-c", "exit('All results have been exported')"], tmp_path, 30, done=done)  # Holehe ends like this when all went well
    threading.Timer(1, lambda: check.stop(check.Nothing())).start()
    began = time.time()
    with pytest.raises(check.HTTPException) as e:
        check._run([sys.executable, "-c", "import time; time.sleep(30)"], tmp_path, 30)
    assert e.value.status_code == 409 and time.time() - began < 10 and not check._ended
    check._run([sys.executable, "-c", "raise SystemExit(3)"], tmp_path, 30)
    fine, stopped, broken = programs()
    assert "finished" in fine["text"] and not fine.get("bad")
    assert "was stopped with the scan" in stopped["text"] and not stopped.get("bad") and stopped["t"] >= began + 0.5  # noted when it ended
    assert broken["bad"]


def test_sites_that_refuse_programs_are_for_you_to_open(monkeypatch):
    names, hand = {s[0] for s in check.SITES}, {s[0] for s in check.BY_HAND}
    assert {"Reddit", "Wikipedia", "Medium", "Letterboxd"} <= hand and not names & hand
    test = {s[0]: s[2] for s in check.SITES}
    monkeypatch.setattr(check, "_get", lambda url, *a, **k: (400, b""))
    assert test["Bluesky"]("nobody") is False
    monkeypatch.setattr(check, "_json", lambda url, *a, **k: (200, {"total": 0}))
    assert test["npm"]("nobody") is None  # it may still exist without having published anything
    monkeypatch.setattr(check, "_json", lambda url, *a, **k: (200, {"total": 3}))
    assert test["npm"]("somebody") is True


def test_the_log_tells_if_your_assistant_got_through(c, clean, monkeypatch):  # noqa: F811
    said = []
    monkeypatch.setattr(log, "add", lambda kind, text, bad=False: said.append((text, bad)))
    monkeypatch.setattr(assistant, "_used", {"time": 0.0})
    ask = lambda key: c.get("/api/assistant/tools", headers={"x-assistant-key": key}).status_code  # noqa: E731
    assistant.disconnect()
    old, new = (json.loads(assistant.connect()["config"])["mcpServers"]["incognito"]["env"]["INCOGNITO_KEY"] for _ in range(2))
    assert ask(old) == 403 and ask(old) == 403 and ask(new) == 200 and ask(new) == 200
    assert [x for x in said if "refused" in x[0]] == [("An assistant was refused: its key is not the newest one from Settings, Assistant", True)]
    assert sum("connected with its new key" in t for t, _ in said) == 1 and old not in str(said) and new not in str(said)
    assistant.disconnect()


def test_the_assistants_search_also_moves_on(c, clean, monkeypatch):  # noqa: F811
    c.post("/api/incognito/settings", json={"search_keys": {"serper": "k1", "tavily": "k2"}})
    asked, got = [], []

    def call(path, body, seconds=180):
        asked.append(body.get("service", "duckduckgo"))
        if asked[-1] == "serper":
            raise inc.files.Bad("Serper refused the search (400).")
        return {"results": [{"url": "https://a.ee"}]}
    monkeypatch.setattr(inc, "call", call)
    monkeypatch.setattr(inc, "bring", lambda label, rows: got.extend(rows))
    assistant._searching(["a", "b"])
    assert asked == ["serper", "tavily", "tavily"] and len(got) == 2 and assistant._search["note"] == ""
