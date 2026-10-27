#!/usr/bin/env python3
"""A local stand-in for GitLab while the cluster runs on this laptop (kind).

Serves bare Git repositories over smart HTTP (git http-backend), read and write, so Argo CD can watch the `qa` and
`main` branches and Jenkins can clone them and push its image-tag commits back, exactly as they will with GitLab on
the VPS. It listens on the kind Docker network's gateway only, so only the kind nodes (and this laptop) reach it.

    python3 infrastructure/kubernetes/cluster/local-git-server.py            # serve ~/.local/share/eagleup-git
    git -c http.postBuffer=1073741824 push http://172.24.0.1:9418/eagleup.git HEAD:qa   # publish a branch to it

On the VPS this file is not used: Argo CD and Jenkins point at GitLab instead.
"""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from wsgiref.simple_server import WSGIRequestHandler, WSGIServer, make_server
from socketserver import ThreadingMixIn

DEFAULT_ROOT = Path.home() / ".local/share/eagleup-git"


class ThreadingWSGIServer(ThreadingMixIn, WSGIServer):
    daemon_threads = True


class QuietHandler(WSGIRequestHandler):
    def log_message(self, format, *args):  # one short line per request
        sys.stderr.write("%s %s\n" % (self.address_string(), format % args))


def make_app(root: Path):
    def app(environ, start_response):
        env = {
            "GIT_PROJECT_ROOT": str(root),
            "GIT_HTTP_EXPORT_ALL": "1",
            "REMOTE_USER": "local",  # http-backend allows pushes only from an authenticated user
            "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        }
        for key in ("REQUEST_METHOD", "QUERY_STRING", "PATH_INFO", "CONTENT_TYPE", "CONTENT_LENGTH", "REMOTE_ADDR"):
            env[key] = environ.get(key, "") or ""
        if environ.get("HTTP_CONTENT_ENCODING"):
            env["HTTP_CONTENT_ENCODING"] = environ["HTTP_CONTENT_ENCODING"]
        if environ.get("HTTP_GIT_PROTOCOL"):
            env["GIT_PROTOCOL"] = environ["HTTP_GIT_PROTOCOL"]
        length = int(env["CONTENT_LENGTH"] or 0)
        body = environ["wsgi.input"].read(length) if length else b""
        result = subprocess.run(["git", "http-backend"], input=body, env=env, capture_output=True)
        head, _, payload = result.stdout.partition(b"\r\n\r\n")
        if not _:
            head, _, payload = result.stdout.partition(b"\n\n")
        status = "200 OK"
        headers = []
        for line in head.decode("latin-1").splitlines():
            if not line.strip():
                continue
            name, _, value = line.partition(":")
            if name.lower() == "status":
                status = value.strip()
            else:
                headers.append((name.strip(), value.strip()))
        if result.returncode != 0 and not result.stdout:
            start_response("500 Internal Server Error", [("Content-Type", "text/plain")])
            return [result.stderr]
        start_response(status, headers)
        return [payload]

    return app


def kind_gateway():
    """The IPv4 gateway of kind's Docker network: the address the kind nodes reach this laptop on."""
    out = subprocess.run(
        ["docker", "network", "inspect", "kind", "--format", "{{range .IPAM.Config}}{{.Gateway}} {{end}}"],
        capture_output=True, text=True, check=True,
    ).stdout.split()
    return next(ip for ip in out if "." in ip)


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=DEFAULT_ROOT)
    parser.add_argument("--host", default=None, help="default: the kind Docker network's gateway")
    parser.add_argument("--port", type=int, default=9418)
    args = parser.parse_args()
    if not args.host:
        args.host = kind_gateway()
    args.root.mkdir(parents=True, exist_ok=True)
    repo = args.root / "eagleup.git"
    if not repo.exists():
        subprocess.run(["git", "init", "--bare", "--initial-branch=main", str(repo)], check=True)
        subprocess.run(["git", "-C", str(repo), "config", "http.receivepack", "true"], check=True)
    print(f"serving {args.root} on http://{args.host}:{args.port}/", flush=True)
    with make_server(args.host, args.port, make_app(args.root), ThreadingWSGIServer, QuietHandler) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
