import json
import os
import socket
import subprocess
import sys
import time

LAB = os.path.dirname(os.path.abspath(__file__))
LOG = os.path.join(LAB, 'node_requests.jsonl')
PORT = 18080


def wait_port(port, timeout=10.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with socket.create_connection(('127.0.0.1', port), timeout=0.5):
                return True
        except OSError:
            time.sleep(0.1)
    return False


def recv_all(sock):
    sock.settimeout(1.0)
    chunks = []
    while True:
        try:
            data = sock.recv(65536)
        except socket.timeout:
            break
        if not data:
            break
        chunks.append(data)
    return b''.join(chunks)


def status_lines(data):
    lines = []
    for line in data.split(b'\r\n'):
        if line.startswith(b'HTTP/'):
            lines.append(line.decode('latin-1'))
    return lines


CASES = {
    'normal_cl4': (
        b'POST /normal HTTP/1.1\r\nHost: lab\r\nContent-Length: 4\r\nConnection: close\r\n\r\ntest'
    ),
    'cl_te_chunked': (
        b'POST /clte HTTP/1.1\r\nHost: lab\r\nContent-Length: 4\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n0\r\n\r\n'
    ),
    'te_cl_body': (
        b'POST /tecl HTTP/1.1\r\nHost: lab\r\nContent-Length: 6\r\nTransfer-Encoding: chunked\r\nConnection: close\r\n\r\n5\r\nHELLO\r\n0\r\n\r\n'
    ),
    'duplicate_cl': (
        b'POST /dupcl HTTP/1.1\r\nHost: lab\r\nContent-Length: 4\r\nContent-Length: 4\r\nConnection: close\r\n\r\ntest'
    ),
    'te_xchunked': (
        b'POST /teobf HTTP/1.1\r\nHost: lab\r\nTransfer-Encoding: xchunked\r\nConnection: close\r\n\r\n0\r\n\r\n'
    ),
    'te_case_chunked': (
        b'POST /tecase HTTP/1.1\r\nHost: lab\r\nTransfer-Encoding: Chunked\r\nConnection: close\r\n\r\n0\r\n\r\n'
    ),
    'te_space_before_colon': (
        b'POST /tespace HTTP/1.1\r\nHost: lab\r\nTransfer-Encoding : chunked\r\nConnection: close\r\n\r\n0\r\n\r\n'
    ),
    'te_chunked_gzip': (
        b'POST /tegzip HTTP/1.1\r\nHost: lab\r\nTransfer-Encoding: chunked, gzip\r\nConnection: close\r\n\r\n0\r\n\r\n'
    ),
    'cl0_pipeline': (
        b'POST /cl0 HTTP/1.1\r\nHost: lab\r\nContent-Length: 0\r\n\r\nGET /smuggled HTTP/1.1\r\nHost: lab\r\nConnection: close\r\n\r\n'
    ),
}


def main():
    if os.path.exists(LOG):
        os.remove(LOG)
    env = dict(os.environ, LOG=LOG)
    proc = subprocess.Popen(
        ['node', os.path.join(LAB, 'node_server.js')],
        cwd=LAB,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        if not wait_port(PORT):
            out, err = proc.communicate(timeout=2)
            print('server failed to start')
            print(out)
            print(err)
            return 1
        for name, raw in CASES.items():
            with socket.create_connection(('127.0.0.1', PORT), timeout=3) as sock:
                sock.sendall(raw)
                data = recv_all(sock)
            print('=== ' + name + ' ===')
            print('request bytes: %d' % len(raw))
            print('response statuses: %s' % (status_lines(data) or ['<none>']))
            print('response bytes: %d' % len(data))
    finally:
        proc.terminate()
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            proc.kill()
        time.sleep(0.2)
    print('=== node request log ===')
    if os.path.exists(LOG):
        with open(LOG, 'r', encoding='utf-8') as fh:
            for line in fh:
                print(line.rstrip())
    return 0


if __name__ == '__main__':
    sys.exit(main())
