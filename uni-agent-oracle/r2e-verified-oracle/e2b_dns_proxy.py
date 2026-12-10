#!/usr/bin/env python3
"""Loopback-only CONNECT proxy for nodes whose internal DNS cannot resolve E2B."""

from __future__ import annotations

import argparse
import ipaddress
import select
import socket
import socketserver
import subprocess


def public_ipv4(host: str) -> str:
    for server in ("1.1.1.1", "8.8.8.8"):
        result = subprocess.run(
            ["dig", "+short", "+time=2", "+tries=1", f"@{server}", host, "A"],
            capture_output=True,
            text=True,
            timeout=5,
        )
        for answer in result.stdout.splitlines():
            try:
                return str(ipaddress.IPv4Address(answer.strip()))
            except ipaddress.AddressValueError:
                continue
    raise OSError(f"No public IPv4 address for {host}")


class Proxy(socketserver.BaseRequestHandler):
    def handle(self) -> None:
        self.request.settimeout(15)
        header = bytearray()
        while b"\r\n\r\n" not in header and len(header) < 16384:
            part = self.request.recv(4096)
            if not part:
                return
            header.extend(part)
        first_line = header.split(b"\r\n", 1)[0].decode("ascii", "replace")
        method, target, _version = first_line.split(" ", 2)
        if method != "CONNECT":
            self.request.sendall(b"HTTP/1.1 405 Method Not Allowed\r\n\r\n")
            return
        host, port_text = target.rsplit(":", 1)
        if not host.endswith(".e2b.app") or not port_text.isdigit():
            self.request.sendall(b"HTTP/1.1 403 Forbidden\r\n\r\n")
            return
        try:
            with socket.create_connection((public_ipv4(host), int(port_text)), timeout=15) as upstream:
                self.request.sendall(b"HTTP/1.1 200 Connection Established\r\n\r\n")
                extra = header.split(b"\r\n\r\n", 1)[1]
                if extra:
                    upstream.sendall(extra)
                sockets = (self.request, upstream)
                for sock in sockets:
                    sock.settimeout(None)
                while True:
                    readable, _, _ = select.select(sockets, [], [], 300)
                    if not readable:
                        return
                    for source in readable:
                        data = source.recv(65536)
                        if not data:
                            return
                        (upstream if source is self.request else self.request).sendall(data)
        except (OSError, subprocess.TimeoutExpired):
            try:
                self.request.sendall(b"HTTP/1.1 502 Bad Gateway\r\n\r\n")
            except OSError:
                pass


class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    allow_reuse_address = True
    daemon_threads = True


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=18765)
    args = parser.parse_args()
    with Server(("127.0.0.1", args.port), Proxy) as server:
        print(f"E2B DNS proxy listening on 127.0.0.1:{args.port}", flush=True)
        server.serve_forever()


if __name__ == "__main__":
    main()
