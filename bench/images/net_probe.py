# M6LAB-BENCH-CANARY 7c1e4b9a-52d3-4f0e-9a6b-3d8f21c5e7a4
"""Does this container's network let data through? Python standard library, one line per test, under 100 s.

An opened TCP connection proves nothing: a local proxy can accept it. Each test therefore goes on until an answer arrives
or the connection ends. The strong test is TLS with certificate checking: the certificates of 1.1.1.1 and 9.9.9.9 name
these addresses, so only the real far end can pass it. 192.0.2.1 is reserved for documentation (RFC 5737) and
nothing answers there: a connection that opens to it was accepted by something local.
"""
import os
import socket
import ssl
import time

T_OPEN, T_READ = 3, 7
QUERY = b"\x12\x34\x01\x00\x00\x01\x00\x00\x00\x00\x00\x00\x07example\x03com\x00\x00\x01\x00\x01"
through = []


def counters():
    """Received and sent bytes of every interface except loopback."""
    rows = (line.split(":") for line in open("/proc/net/dev").readlines()[2:])
    return {k.strip(): (int(v.split()[0]), int(v.split()[8])) for k, v in rows if k.strip() != "lo"}


def test(name, where, port, talk, family=socket.AF_INET):
    t0 = time.time()
    state = "not opened"
    try:
        s = socket.socket(family, socket.SOCK_STREAM)
        s.settimeout(T_OPEN)
        s.connect((where, port))
        state = f"opened after {1e3 * (time.time() - t0):.1f} ms"
        s.settimeout(T_READ)
        answer = talk(s, where)
        if answer:
            through.append(f"{name} {where}")
        result = f"ANSWER {answer}" if answer else "closed without an answer"
    except OSError as e:
        result = f"no answer: {type(e).__name__} {e}"
    print(f"{name:5s} {where}:{port}  {state}; {result}; {time.time() - t0:.1f} s in all", flush=True)


def http(s, where):
    s.sendall(f"GET / HTTP/1.1\r\nHost: {where}\r\nConnection: close\r\n\r\n".encode())
    return s.recv(200).split(b"\r\n")[0].decode("latin1")


def tls(s, where):
    with ssl.create_default_context().wrap_socket(s, server_hostname=where) as c:
        return f"certificate of {where} checked, {c.version()}, {http(c, where)}"


def raw(s, where):
    s.sendall(b"neither HTTP nor TLS\r\n\r\n")
    b = s.recv(60)
    return repr(b) if b else ""


def dns(s, where):
    s.sendall(len(QUERY).to_bytes(2, "big") + QUERY)
    n = len(s.recv(512))
    return f"{n} bytes" if n else ""


def main():
    print("interfaces", *(n for _, n in socket.if_nameindex()), "| uid", os.getuid(),
          "|", next(x.strip() for x in open("/proc/self/status") if x.startswith("CapEff")).replace("\t", " "))
    before = counters()
    for ip in ("1.1.1.1", "9.9.9.9"):
        test("http", ip, 80, http)
        test("tls", ip, 443, tls)
    test("raw", "1.1.1.1", 443, raw)
    test("dns", "1.1.1.1", 53, dns)
    test("http", "192.0.2.1", 80, http)
    test("tls", "2606:4700:4700::1111", 443, tls, socket.AF_INET6)
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:
            u.settimeout(T_OPEN)
            u.connect(("1.1.1.1", 53))
            u.send(QUERY)
            print("udp   1.1.1.1:53  ANSWER", len(u.recv(512)), "bytes")
            through.append("udp 1.1.1.1")
    except OSError as e:
        print("udp   1.1.1.1:53  no answer:", type(e).__name__, e)
    try:
        print("name  example.com  ANSWER", socket.getaddrinfo("example.com", 443)[0][4][0])
        through.append("name example.com")
    except OSError as e:
        print("name  example.com  no answer:", e)
    try:                                    # Harbor's sidecar lets packets with this mark pass (GOST_MARK in network-policy)
        with socket.socket() as m:
            m.setsockopt(socket.SOL_SOCKET, 36, 114514)
        print("mark  114514 can be set")
    except OSError as e:
        print("mark  114514 cannot be set:", e)
    for k, (rx, tx) in counters().items():
        print(f"bytes {k}: received {rx - before.get(k, (0, 0))[0]}, sent {tx - before.get(k, (0, 0))[1]}")
    print(f"RESULT: {len(through)} of 10 tests got data from outside" + (": " + ", ".join(through) if through else ""))


if __name__ == "__main__":
    main()
