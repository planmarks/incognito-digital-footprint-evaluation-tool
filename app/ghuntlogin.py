"""Signs GHunt in to Google without its questions in a terminal. Started by check.py with GHunt's own Python.

The code from Google's sign-in page comes in on stdin, not in the command, which other programs can see. How it went is written to result.json,
never the code or a key. A sign-in that worked before stays until the new one works.
"""
import asyncio
import json
import re
import sys
from types import SimpleNamespace


class Gentle:
    """Google leaves out what an account does not have, such as a last name. GHunt then takes the whole answer for a refusal."""
    def __init__(self, client):
        self.client, self.error = client, ""

    async def post(self, *a, **k):
        text = (await self.client.post(*a, **k)).text
        if re.search(r"^Token=.", text, re.M):
            text += "".join(f"\n{x}=" for x in ("Email", "services", "firstName", "lastName") if not re.search(rf"^{x}=", text, re.M))
        else:
            got = re.search(r"^Error=(\w{1,40})", text, re.M)
            self.error = got[1] if got else ""
        return SimpleNamespace(text=text)


async def sign_in(code):
    import httpx
    from ghunt import errors
    from ghunt.helpers import auth
    from ghunt.helpers.utils import get_httpx_client
    from ghunt.objects.base import GHuntCreds
    client = get_httpx_client()
    gentle = Gentle(client)
    try:
        creds = GHuntCreds()
        creds.android.master_token, _, email, name = await auth.android_master_auth(gentle, code)
        creds.cookies = creds.osids = {"a": "a"}  # as GHunt does it: they must not be empty
        await auth.gen_cookies_and_osids(client, creds)
        creds.save_creds(silent=True)
        return {"email": email.strip()[:200], "name": name.strip()[:200]}
    except errors.GHuntAndroidMasterAuthError:
        return {"error": "refused", "why": gentle.error}
    except httpx.TransportError as e:
        return {"error": "offline", "why": type(e).__name__}
    except Exception as e:  # Google took the code, and then something else went wrong
        return {"error": "half", "why": type(e).__name__}
    finally:
        await client.aclose()


if __name__ == "__main__":
    out = asyncio.run(sign_in(sys.stdin.read().strip()))
    with open("result.json", "w", encoding="utf-8") as f:
        json.dump(out, f)
