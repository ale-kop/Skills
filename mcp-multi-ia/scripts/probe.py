#!/usr/bin/env python3
"""Check a remote MCP server from the outside. Read only (it may open an MCP session).

Usage: python3 probe.py https://example.com/mcp
Optional: MCP_TOKEN in the environment also tests tools/list (read only). A server
that answers without login is tested without a token.
Standard library only. Exit code 1 if any check fails.
"""
import json
import os
import socket
import ssl
import sys
import time
import urllib.error
import urllib.request
from http.client import HTTPResponse
from urllib.parse import urlsplit

UA = "mcp-probe/1.0"
ACCEPT = "application/json, text/event-stream"
failed = False


def report(status, name, detail=""):
    global failed
    failed |= status == "FAIL"
    print(f"{status:5} {name}" + (f": {detail}" if detail else ""))


def check(ok, name, detail=""):
    report("OK" if ok else "FAIL", name, "" if ok else detail)
    return ok


def get_json(url):
    try:
        req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.load(r)
            return (data, "") if isinstance(data, dict) else (None, "not a JSON object")
    except (OSError, ValueError) as e:
        return None, str(e)


def post(url, body, headers, mode):
    """mode: length | late-body | late-end (chunked, with a pause before that part)."""
    u = urlsplit(url)
    tls = u.scheme == "https"
    sock = socket.create_connection((u.hostname, u.port or (443 if tls else 80)), 15)
    if tls:
        sock = ssl.create_default_context().wrap_socket(sock, server_hostname=u.hostname)
    with sock:
        sock.settimeout(20)
        path = (u.path or "/") + (f"?{u.query}" if u.query else "")
        head = {"Host": u.netloc, "User-Agent": UA, "Accept": ACCEPT, "Connection": "close", **headers}
        head.update({"Content-Length": str(len(body))} if mode == "length" else {"Transfer-Encoding": "chunked"})
        sock.sendall((f"POST {path} HTTP/1.1\r\n" + "".join(f"{k}: {v}\r\n" for k, v in head.items() if v is not None) + "\r\n").encode())
        if mode == "length":
            sock.sendall(body)
        else:
            time.sleep(0.4 if mode == "late-body" else 0)
            sock.sendall(b"%x\r\n%s\r\n" % (len(body), body))
            time.sleep(0.4 if mode == "late-end" else 0)
            sock.sendall(b"0\r\n\r\n")
        r = HTTPResponse(sock, method="POST")
        r.begin()
        return r.status, r.headers, r.read()


def signature(result):
    """Status and OAuth error: enough to tell whether the server read the body."""
    try:
        data = json.loads(result[2])
        error = data.get("error") if isinstance(data, dict) else None
    except ValueError:
        error = None
    return result[0], json.dumps(error)


def rpc(method, params):
    return json.dumps({"jsonrpc": "2.0", "id": 1, "method": method, "params": params}).encode()


INIT = rpc("initialize", {"protocolVersion": "2025-11-25", "capabilities": {},
                          "clientInfo": {"name": "probe", "version": "1"}})


def well_known(url):
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}/.well-known/oauth-protected-resource{u.path.rstrip('/')}"


def discovery(url):
    """Returns (token endpoint or None, whether the server answers without login)."""
    init = INIT
    status, headers, _ = post(url, init, {"Content-Type": "application/json"}, "length")
    is_open = status == 200
    if is_open:
        if get_json(well_known(url))[0] is None:
            report("INFO", "no login and no OAuth metadata: OAuth checks skipped")
            return None, True
        report("INFO", "initialize answers without a token, but there is OAuth metadata (mixed authentication)")
    else:
        check(status == 401, "401 without a token", f"got {status}")
        # Frameworks often redirect to the login page when the client does not ask for JSON.
        for label, accept in (("Accept: */*", "*/*"), ("no Accept", None)):
            got, extra, _ = post(url, init, {"Content-Type": "application/json", "Accept": accept}, "length")
            check(got == 401 and "resource_metadata=" in extra.get("WWW-Authenticate", ""),
                  f"401 with resource_metadata, {label}", f"got {got} {extra.get('Location', '')}".strip())
    challenge = headers.get("WWW-Authenticate", "")
    meta_url = well_known(url)
    if not is_open and check("resource_metadata=" in challenge, "WWW-Authenticate has resource_metadata", challenge or "header missing"):
        meta_url = challenge.split("resource_metadata=", 1)[1].split(",")[0].strip().strip('"')

    resource, error = get_json(meta_url)
    if not check(resource is not None, "protected resource metadata", f"{meta_url} {error}"):
        return None, is_open
    check(resource.get("resource") == url, "resource equals the URL typed by the user", f"{resource.get('resource')!r}")
    issuers = resource.get("authorization_servers") or []
    if not check(bool(issuers), "authorization_servers is not empty"):
        return None, is_open

    i = urlsplit(issuers[0])
    base, path = f"{i.scheme}://{i.netloc}", i.path.rstrip("/")
    server = None
    for candidate in (f"{base}/.well-known/oauth-authorization-server{path}",
                      f"{base}/.well-known/openid-configuration{path}",
                      f"{base}{path}/.well-known/openid-configuration"):
        server, error = get_json(candidate)
        if server is not None:
            break
    if not check(server is not None, "authorization server metadata", error):
        return None, is_open
    if path:  # Gemini's guide appends to the issuer; it was also seen using the RFC 8414 form above
        appended = f"{base}{path}/.well-known/"
        found, error = get_json(appended + "oauth-authorization-server")
        if found is None and get_json(appended + "openid-configuration")[0] is not None:
            report("INFO", f"only openid-configuration under {appended}: Gemini asks for oauth-authorization-server first")
        else:
            ok = found is not None and found.get("issuer") == issuers[0]
            report("OK" if ok else "WARN", "issuer with a path: metadata where Gemini's guide says it looks",
                   "" if ok else f"{appended}oauth-authorization-server {error}")
    check(server.get("issuer") == issuers[0], "issuer equals authorization_servers[0]", f"{server.get('issuer')!r}")
    for key in ("authorization_endpoint", "token_endpoint", "registration_endpoint"):
        check(bool(server.get(key)), key, "missing")
    for key, value in (("response_types_supported", "code"), ("code_challenge_methods_supported", "S256"),
                       ("grant_types_supported", "refresh_token"), ("token_endpoint_auth_methods_supported", "none")):
        check(value in (server.get(key) or []), f"{key} has {value}", f"{server.get(key)}")
    return server.get("token_endpoint"), is_open


def chunked_token(token_url):
    """An invalid grant: never issues a token, but the error shows if the body was read."""
    form = {"Content-Type": "application/x-www-form-urlencoded"}
    body = b"grant_type=authorization_code&client_id=mcp-probe&code=invalid&code_verifier=" + b"v" * 43
    full = signature(post(token_url, body, form, "length"))
    empty = signature(post(token_url, b"", form, "length"))
    if full == empty:
        report("SKIP", "chunked body", f"inconclusive, same answer with and without a body {full}; set MCP_TOKEN")
        return
    for mode in ("late-body", "late-end"):
        got = signature(post(token_url, body, form, mode))
        if got == full:
            report("OK", f"chunked body, {mode} (token endpoint)")
        else:
            report("FAIL", f"chunked body, {mode} (token endpoint)",
                   "body lost before the application" if got == empty else f"expected {full}, got {got}")


def parse(body):
    """JSON or SSE: in a stream, the answer is the message with an id."""
    text = body.decode("utf-8", "replace")
    if text.lstrip().startswith("{"):
        return json.loads(text)
    for line in text.splitlines():
        if line.startswith("data:") and line[5:].strip():
            message = json.loads(line[5:])
            if "id" in message and ("result" in message or "error" in message):
                return message
    return {}


def tools(url, token):
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    status, answer, body = post(url, INIT, headers, "length")
    if not check(status == 200, "initialize", f"HTTP {status}"):
        return
    version = (parse(body).get("result") or {}).get("protocolVersion")
    check(version == "2025-11-25", "negotiates protocol 2025-11-25", f"got {version}")
    headers["MCP-Protocol-Version"] = version or "2025-11-25"
    if answer.get("Mcp-Session-Id"):  # stateful servers refuse calls without it
        headers["Mcp-Session-Id"] = answer["Mcp-Session-Id"]
    post(url, b'{"jsonrpc":"2.0","method":"notifications/initialized"}', headers, "length")
    for mode in ("length", "late-body", "late-end"):
        status, _, body = post(url, rpc("tools/list", {}), headers, mode)
        if not check(status == 200, f"tools/list, {mode}", f"HTTP {status}") or mode != "length":
            continue
        result = parse(body).get("result") or {}
        found = result.get("tools", [])
        bare = [t["name"] for t in found if "readOnlyHint" not in (t.get("annotations") or {})]
        report("INFO", f"{len(found)} tools on the first page")
        if result.get("nextCursor"):
            report("WARN", "tools/list has a second page; some clients do not fetch it")
        if bare:
            report("WARN", "tools without readOnlyHint", ", ".join(bare))
        big = []
        for t in found:
            props = (t.get("inputSchema") or {}).get("properties") or {}
            for key in ("limit", "per_page", "page_size", "pageSize"):
                top = props[key].get("maximum") if isinstance(props, dict) and isinstance(props.get(key), dict) else None
                if isinstance(top, (int, float)) and top > 50:
                    big.append(f"{t['name']} ({key} up to {top})")
        if big:
            report("WARN", "measure the largest page of", ", ".join(big))


def main():
    if len(sys.argv) != 2 or urlsplit(sys.argv[1]).scheme not in ("http", "https"):
        sys.exit(__doc__)
    url, token = sys.argv[1], os.environ.get("MCP_TOKEN")
    if urlsplit(url).scheme == "http" and token and urlsplit(url).hostname not in ("localhost", "127.0.0.1"):
        sys.exit("Refusing to send MCP_TOKEN over plain HTTP.")
    try:
        token_url, is_open = discovery(url)
        if token_url:
            chunked_token(token_url)
        if token or is_open:
            tools(url, token)
        else:
            report("SKIP", "tools/list", "set MCP_TOKEN to test it")
    except (OSError, ValueError) as e:
        report("FAIL", "connection", repr(e))
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
