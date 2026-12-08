"""Única rota HTTP da prova de conceito."""


def application(environ, start_response):
    method = environ["REQUEST_METHOD"]
    headers = [("Cache-Control", "no-store"), ("Content-Type", "application/json")]
    body = b'{"ok":true}\n'
    if environ["PATH_INFO"] != "/healthz" or environ["QUERY_STRING"]:
        status, body = "404 Not Found", b""
    elif method not in {"GET", "HEAD"}:
        status, body = "405 Method Not Allowed", b""
        headers.append(("Allow", "GET, HEAD"))
    else:
        status = "200 OK"
    headers.append(("Content-Length", str(len(body))))
    start_response(status, headers)
    return [b"" if method == "HEAD" else body]
