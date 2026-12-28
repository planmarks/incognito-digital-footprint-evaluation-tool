"""http://incognito.local: hands your browser over to the page at http://localhost:8091, and does nothing else.

The installer writes the name into the hosts file of this computer, so it means this computer and is never asked for on the network. The page
stays at localhost: under any other name without https a browser says "Not secure", and does not let a page copy text or show pop-ups.

On Ubuntu it is a service of its own (system/incognito-name.service), as port 80 needs a right that the page must not have. On Windows the
service of the page starts it. Only Python's own parts are used.
"""
import os
from http.server import BaseHTTPRequestHandler
from socketserver import TCPServer, ThreadingMixIn

NAME = "incognito.local"
IP = "127.0.0.91"  # this computer, as all of 127..., but not the one of localhost: another web server here keeps http://localhost
PAGE = "http://localhost:8091/"


def is_name(host):
    """host: what the browser says it looks for, perhaps with a port."""
    return host.strip().lower().partition(":")[0].rstrip(".") == NAME


class Answer(BaseHTTPRequestHandler):
    timeout = 5
    server_version, sys_version = "Incognito", ""

    def do_GET(self):
        mine = is_name(self.headers.get("Host") or "")
        self.send_response(307 if mine else 404)
        if mine:
            self.send_header("Location", PAGE)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", "0")
        self.end_headers()

    do_HEAD = do_GET

    def log_message(self, *_):
        pass


class Server(ThreadingMixIn, TCPServer):
    daemon_threads = True
    allow_reuse_address = os.name != "nt"  # on Windows this means something else: two programs on one port


def serve(port=80):
    """OSError: another program has the port. It keeps it."""
    with Server((IP, port), Answer) as s:
        s.serve_forever()


if __name__ == "__main__":
    serve()
