"""GHunt's Google sign-in on the page, and the default settings of scans."""
import asyncio
import base64
import json
import sys
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from test_incognito import ANNA, KEY, clean, me  # noqa: F401
from test_private import c  # noqa: F401

from app import check, ghuntlogin
from private import files
from private import incognito as inc

CODE = "oauth2_4/0AVG7fiQ-abc_DEF.123456789"


@pytest.mark.parametrize("text", [CODE, f"  {CODE}\n", f"oauth_token\t{CODE}\t.accounts.google.com\t/", f'"{CODE}"', CODE.replace("/", "%2F"),
                                  base64.b64encode(json.dumps({"cookies": {"SID": "secret"}, "oauth_token": CODE}).encode()).decode()])
def test_the_code_is_found_in_what_was_pasted(monkeypatch, text):
    sent = []
    monkeypatch.setattr(inc, "call", lambda path, body, seconds: sent.append((path, body)) or {"email": "spare@x.ee"})
    assert inc.google_sign_in(text)["email"] == "spare@x.ee"
    assert sent == [("/ghunt-login", {"code": CODE})]  # nothing else, no cookies


@pytest.mark.parametrize("text", ["", "hello", "oauth2_4/", "aas_et/abc", "ä" * 20, base64.b64encode(b'{"cookies": {}}').decode(), base64.b64encode(b"[1]").decode(), base64.b64encode(b"\xff\xfe\xff").decode()])
def test_something_else_was_pasted(monkeypatch, text):
    monkeypatch.setattr(inc, "call", lambda *_: pytest.fail("asked"))
    with pytest.raises(files.Bad, match="not the code"):
        inc.google_sign_in(text)


@pytest.fixture()
def helper(monkeypatch, tmp_path):
    monkeypatch.setenv("INCOGNITO_CHECK_KEY", KEY)
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path))
    monkeypatch.setattr(check, "OSINT", tmp_path / "osint")
    monkeypatch.setattr(check, "WIN", False)
    monkeypatch.setitem(check._ghunt, "out", False)
    (tmp_path / "osint/ghunt/bin").mkdir(parents=True)
    (tmp_path / "osint/ghunt/bin/ghunt").write_text("")
    (tmp_path / ".malfrats/ghunt").mkdir(parents=True)
    t = TestClient(check.app, headers={"x-check-key": KEY})
    return lambda path, body={}: t.post(path, json=body)  # noqa: B006


def test_sign_in_and_out(helper, monkeypatch, tmp_path):
    says, ran = {}, []

    def run(cmd, out, seconds, done=None, feed=None):
        ran.append((" ".join(map(str, cmd)), feed))
        if says:
            (Path(out) / "result.json").write_text(json.dumps(says))
            if "email" in says:
                (tmp_path / ".malfrats/ghunt/creds.m").write_text("key")
        return 0, ""
    monkeypatch.setattr(check, "_run", run)
    go = lambda: helper("/ghunt-login", {"code": CODE})  # noqa: E731
    assert helper("/ghunt-login", {"code": "--help"}).status_code == 422 and not ran
    assert go().status_code == 502  # it broke down
    for error, status, words in (("refused", 400, "only once"), ("offline", 502, "could not be reached"), ("half", 502, "another Google account")):
        says.update(error=error, why="BadAuthentication")
        r = go()
        assert r.status_code == status and words in r.json()["detail"] and "(BadAuthentication)" in r.json()["detail"] and CODE not in r.text
    assert helper("/tools").json()["ghunt_signed_in"] is False
    says.clear()
    says.update(email="spare@x.ee", name="Spare")
    check._ghunt["out"] = True
    assert go().json() == {"email": "spare@x.ee", "name": "Spare"}
    assert all(CODE not in cmd and feed == CODE for cmd, feed in ran)  # other programs can see a command
    has = helper("/tools").json()
    assert has["ghunt_signed_in"] and has["ghunt_who"] == "spare@x.ee" and has["ghunt_out"] is False
    assert helper("/ghunt-logout").json() == {"was": True} and helper("/ghunt-logout").json() == {"was": False}
    assert helper("/tools").json()["ghunt_signed_in"] is False and not list((tmp_path / ".malfrats/ghunt").iterdir())


def test_it_shows_that_the_sign_in_ran_out(helper, monkeypatch, tmp_path):
    (tmp_path / ".malfrats/ghunt/creds.m").write_text("key")
    said = ["Your session is invalid."]
    monkeypatch.setattr(check, "_run", lambda *a, **k: (1, said[0]))
    r = helper("/ghunt", {"email": "kim@x.ee"})
    assert r.status_code == 409 and "Settings, Scans" in r.json()["detail"] and helper("/tools").json()["ghunt_out"] is True
    said[0] = "[-] The target wasn't found."
    helper("/ghunt", {"email": "kim@x.ee"})
    assert helper("/tools").json()["ghunt_out"] is False  # it works again


def test_a_program_reads_what_it_is_fed(monkeypatch, tmp_path):
    monkeypatch.setenv("STATE_DIRECTORY", str(tmp_path))
    code, said = check._run([sys.executable, "-c", "import sys; print(sys.stdin.read()[::-1])"], tmp_path, 60, feed="abc")
    assert code == 0 and "cba" in said


def ghunt(monkeypatch, answer, then=None):
    """Stands in for the parts of GHunt that ghuntlogin.py uses. answer: what Google says to the code."""
    saved = []

    class Creds:
        def __init__(self):
            self.android = SimpleNamespace(master_token="")

        def save_creds(self, silent):
            saved.append((self.android.master_token, self.cookies))
    err = {n: type(n, (Exception,), {}) for n in ("GHuntAndroidMasterAuthError",)}

    async def master(client, code):  # as in GHunt 2.3.4
        got = dict(x.split("=", 1) for x in (await client.post("https://x", data={"Token": code})).text.split("\n") if "=" in x)
        for k in ("Token", "Email", "services", "firstName", "lastName"):
            if k not in got:
                raise err["GHuntAndroidMasterAuthError"](k)
        return got["Token"], got["services"].split(","), got["Email"], f"{got['firstName']} {got['lastName']}"

    async def cookies(client, creds):
        if then:
            raise then
        creds.cookies = {"SID": "1"}

    class Client:
        async def post(self, *a, **k):
            if isinstance(answer, Exception):
                raise answer
            return SimpleNamespace(text=answer)

        async def aclose(self):
            pass
    mods = {"ghunt": {}, "ghunt.errors": err, "ghunt.helpers": {}, "ghunt.helpers.auth": {"android_master_auth": master, "gen_cookies_and_osids": cookies},
            "ghunt.helpers.utils": {"get_httpx_client": Client}, "ghunt.objects": {}, "ghunt.objects.base": {"GHuntCreds": Creds}}
    for name, has in mods.items():
        m = ModuleType(name)
        m.__dict__.update(has)
        monkeypatch.setitem(sys.modules, name, m)
        if "." in name:
            setattr(sys.modules[name.rpartition(".")[0]], name.rpartition(".")[2], m)
    return saved


def test_ghunt_login(monkeypatch):
    import httpx
    go = lambda: asyncio.run(ghuntlogin.sign_in(CODE))  # noqa: E731
    saved = ghunt(monkeypatch, "Token=aas_et/key=\nEmail=spare@x.ee\nservices=mail,hist\nfirstName=Spare")  # no last name
    assert go() == {"email": "spare@x.ee", "name": "Spare"} and saved == [("aas_et/key=", {"SID": "1"})]
    saved = ghunt(monkeypatch, "Error=BadAuthentication\nInfo=x")
    assert go() == {"error": "refused", "why": "BadAuthentication"} and not saved
    saved = ghunt(monkeypatch, httpx.ConnectError("no"))
    assert go() == {"error": "offline", "why": "ConnectError"} and not saved
    saved = ghunt(monkeypatch, "Token=aas_et/key\nEmail=spare@x.ee", then=RuntimeError(f"secret {CODE}"))
    assert go() == {"error": "half", "why": "RuntimeError"} and not saved  # the sign-in from before stays, and no secret is told


def test_default_settings(c, clean):  # noqa: F811
    me(c)
    a = c.post("/api/incognito/family", json=ANNA).json()["id"]
    save = lambda q="", **k: c.post("/api/incognito/settings" + q, json=k).status_code  # noqa: E731
    now = lambda: c.get("/api/incognito").json()["settings"]  # noqa: E731
    pages = {"region": "us-en", "names": ["Kim Tamm"], "words": ["Bakery"], "sites": ["x.ee"], "podcasts": False, "profile": False, "paid_first": False}
    change = lambda: (save(auto=True, hibp_key="abc", tools=dict.fromkeys(inc.TOOLS, False), search_keys={"serper": "k"}, skip={"emails": ["kim@x.ee"]}, pages=pages), save("?person=" + a, pages=pages))  # noqa: E731
    assert change() == (200, 200)
    d = inc.load()
    d["marks"]["leak/Shop"] = "me"
    inc._save(d)
    assert c.post("/api/incognito/settings/default", json={}).status_code == 200
    s = now()
    assert s["auto"] is False and s["tools"] == inc.TOOLS and s["pages"] == {**inc.PAGES, "names": ["Kim Tamm"], "words": ["Bakery"]}
    assert s["hibp"] is True and s["search_keys"]["serper"] is True and s["skip"] == {"emails": ["kim@x.ee"]} and inc.load()["marks"] == {"leak/Shop": "me"}
    with inc.person(a):
        assert inc.load()["settings"]["pages"]["region"] == "us-en"  # her page search was not touched
    change()
    assert c.post("/api/incognito/settings/default?person=" + a, json={"everything": True}).status_code == 200
    s = now()
    assert s["auto"] is False and s["hibp"] is False and not any(s["search_keys"].values()) and s["pages"]["region"] == "us-en"  # yours stays when hers is restored
    with inc.person(a):
        assert inc.load()["settings"]["pages"] == inc.PAGES
    assert inc.PAGES["names"] == [] and inc.TOOLS["sherlock"] is True  # the defaults themselves did not change


def test_details_of_each_person(c, clean):  # noqa: F811
    a = c.post("/api/incognito/family", json=ANNA).json()["id"]
    c.post("/api/incognito/details", json={"nationality": "Estonian"})
    c.post("/api/incognito/details?person=" + a, json={"nationality": "Finnish"})
    assert c.get("/api/incognito/details").json()["nationality"] == "Estonian" and c.get("/api/incognito/details?person=" + a).json()["nationality"] == "Finnish"
