"""Starting over: a vault or a whole Incognito whose password was forgotten."""
import json
import time

import pytest
from fastapi.testclient import TestClient
from test_dossier import full  # noqa: F401
from test_incognito import ANNA, clean  # noqa: F401
from test_private import c  # noqa: F401

from app import auth
from private import files, household, letters, log, main, notify, reset, vault
from private import incognito as inc

ROOT = files.ROOT


@pytest.fixture(autouse=True)
def helper(monkeypatch):
    """The online helper, which only keeps GHunt's sign-in here."""
    asked = []
    monkeypatch.setattr(inc, "call", lambda path, body, seconds=0: asked.append(path) or {"was": True})
    return asked


@pytest.fixture()
def back(c):  # noqa: F811
    """Afterwards the other tests can sign in as before."""
    yield
    (ROOT / "service.log").unlink(missing_ok=True)
    auth.sign_out_all()
    auth.set_password("private test pw")
    c.headers["Authorization"] = "Bearer " + c.post("/api/login", json={"password": "private test pw"}).json()["token"]


def test_a_forgotten_vault_password(full):  # noqa: F811
    r = lambda pw: full.post("/api/vault/reset", json={"password": pw})  # noqa: E731
    full.post("/api/vault/create", json={"password": "old vault pass"})
    full.post("/api/vault/save", json={"entries": [{"where": "mail", "password": "abc"}]})
    full.post("/api/incognito/mark", json={"keys": ["password/mail", "leak/Shop"], "value": "me"})
    vault.lock()
    for _ in range(5):
        full.post("/api/vault/unlock", json={"password": "not this one"})
    before = vault.path().read_bytes()
    assert r("short").status_code == 400 and vault.path().read_bytes() == before  # nothing is deleted for a password that is too short
    assert r("new vault pass").json() == {"entries": []}
    s = full.get("/api/vault").json()
    assert s["exists"] and s["open"]
    d = inc.load()
    assert "passwords" not in d["results"] and d["marks"] == {"leak/Shop": "me"} and d["results"]["breaches"]["items"]  # only what was about the old passwords is gone
    assert full.get("/api/incognito").json()["summary"]["passwords_total"] == 0
    vault.lock()
    assert full.post("/api/vault/unlock", json={"password": "old vault pass"}).status_code == 400
    assert full.post("/api/vault/unlock", json={"password": "new vault pass"}).status_code == 200


def test_it_needs_a_yes_and_a_good_password(full, back):  # noqa: F811
    out = TestClient(main.app, base_url="http://localhost:8091")  # not signed in
    was = (ROOT / "auth.json").read_bytes()
    assert out.post("/api/reset", json={"password": "a new password"}).status_code == 422
    assert out.post("/api/reset", json={"sure": "yes", "password": "a new password"}).status_code == 422
    assert "10 characters" in out.post("/api/reset", json={"sure": "RESET", "password": "short"}).json()["detail"]
    assert out.post("/api/reset", content=json.dumps({"sure": "RESET", "password": "a new password"}), headers={"Content-Type": "text/plain"}).status_code == 415  # what another website could send
    assert out.post("/api/reset", json={"sure": "RESET", "password": "a new password"}, headers={"Host": "evil.example"}).status_code == 403
    assert (ROOT / "auth.json").read_bytes() == was and full.get("/api/incognito").json()["results"]["breaches"]["items"]


def test_everything_goes(full, back, helper):  # noqa: F811
    who = full.post("/api/incognito/family", json=ANNA)
    assert who.status_code == 200
    full.post("/api/vault/create", json={"password": "old vault pass"})
    full.post("/api/incognito/letter/sent", json={"name": "News", "found": "https://news.ee/1", "kind": "erase", "about": "page/https://news.ee/1"})
    full.post("/api/assistant/connect")
    notify.record("x", "About Kim", "text")
    log.add("start", "Kim Õun was here")
    log.flush()
    (ROOT / "me" / ".incognito-log-place.json").write_text('{"boot": "b", "last": 7}')
    (ROOT / "service.log").write_text("Kim")
    inc._run.update(events=[{"n": 1, "text": "Kim"}], last=1)
    out = TestClient(main.app, base_url="http://localhost:8091")
    r = out.post("/api/reset", json={"sure": "RESET", "password": "a new password"})
    assert r.status_code == 200 and r.json()["left"] == "" and helper == ["/ghunt-logout"]
    log.flush()
    left = {p.name: p.read_text(encoding="utf-8") for p in ROOT.rglob("*") if p.is_file()}
    assert set(left) <= {"auth.json", "service.log", ".incognito-log-place.json", ".incognito-log-system.jsonl"} and not any("Kim" in x for x in left.values())
    assert json.loads(left[".incognito-log-place.json"])["last"] == 7 and "was reset" in left[".incognito-log-system.jsonl"]  # older notes of the helper do not come back
    assert full.get("/api/me").status_code == 401  # who was signed in is out
    assert out.post("/api/login", json={"password": "private test pw"}).status_code == 401
    out.headers["Authorization"] = "Bearer " + r.json()["token"]
    s = out.get("/api/incognito").json()
    assert s["results"] == {} and s["marks"] == {} and s["family"] == [] and out.get("/api/me").json()["name"] == "" and not letters.asks()
    assert out.get("/api/vault").json()["exists"] is False and out.get("/api/notifications").json()["items"] == [] and out.get("/api/incognito/progress").json()["events"] == []


def test_what_runs_is_stopped_first(full, back, monkeypatch):  # noqa: F811
    monkeypatch.setattr(reset, "PATIENCE", 0.5)
    monkeypatch.setitem(household._run, "running", True)
    with pytest.raises(files.Bad, match="Nothing was deleted"):
        reset.reset("a new password")
    assert inc.load()["results"] and auth.login("private test pw", "t")
    monkeypatch.setitem(household._run, "running", False)
    began = []

    def slow(_):  # a check that ends only when it is told to
        began.append(1)
        while not inc._run["stop"]:
            time.sleep(0.01)
        return {"items": []}
    monkeypatch.setattr(inc, "_breaches", slow)
    monkeypatch.setattr(reset, "PATIENCE", 20)
    inc.start(["breaches"])
    inc._queue.append(("", ["breaches"], "deep"))  # nobody is checked after it either
    while not began:
        time.sleep(0.01)
    reset.reset("a new password")
    time.sleep(0.3)
    assert len(began) == 1 and not inc._run["running"] and inc.load()["results"] == {}


def test_a_file_that_cannot_go(full, back, monkeypatch):  # noqa: F811
    real = reset._delete

    def fails(p, new):
        if p.name == ".incognito.json":
            raise files.Bad("Not everything could be deleted")
        real(p, new)
    monkeypatch.setattr(reset, "_delete", fails)
    with pytest.raises(files.Bad, match="Not everything"):
        reset.reset("a new password")
    assert auth.login("private test pw", "t") and not auth.login("a new password", "t")  # what is left stays behind the old password
    monkeypatch.setattr(reset, "_delete", real)
    reset.reset("a new password")  # and it can be tried again
    assert auth.login("a new password", "t") and inc.load()["results"] == {}


def test_wipe_keeps_the_password(full, back, monkeypatch):  # noqa: F811
    out = TestClient(main.app, base_url="http://localhost:8091")  # not signed in
    assert out.post("/api/wipe", json={"sure": "DELETE"}).status_code == 401
    assert full.post("/api/wipe", json={}).status_code == 422 and full.post("/api/wipe", json={"sure": "yes"}).status_code == 422
    assert inc.load()["results"] and (ROOT / "me").is_dir()
    was = (ROOT / "auth.json").read_bytes()
    monkeypatch.setattr(reset, "PATIENCE", 0.3)
    monkeypatch.setitem(household._run, "running", True)
    assert "Nothing was deleted" in full.post("/api/wipe", json={"sure": "DELETE"}).json()["detail"]
    assert full.get("/api/me").status_code == 200 and inc.load()["results"]  # it did not work: still signed in, nothing is gone
    monkeypatch.setitem(household._run, "running", False)

    def off(*_):
        raise inc.Off("not running")
    monkeypatch.setattr(inc, "call", off)
    r = full.post("/api/wipe", json={"sure": "DELETE"}).json()
    assert "GHunt" in r["left"]  # it says what it could not reach
    assert (ROOT / "auth.json").read_bytes() == was and full.get("/api/me").status_code == 401
    out.headers["Authorization"] = "Bearer " + r["token"]
    s = out.get("/api/incognito").json()
    assert s["results"] == {} and s["marks"] == {} and out.get("/api/me").json()["name"] == ""
    assert out.post("/api/login", json={"password": "private test pw"}).status_code == 200


def test_a_wipe_that_cannot_delete_does_not_speak_of_an_old_password(monkeypatch, tmp_path):
    def fails(*_a, **_k):
        raise OSError
    monkeypatch.setattr(reset.time, "sleep", lambda _: None)
    monkeypatch.setattr(type(tmp_path), "unlink", fails)
    for new, there in ((True, True), (False, False)):
        with pytest.raises(files.Bad) as e:
            reset._delete(tmp_path / "x", new)
        assert ("old password" in str(e.value)) is there
