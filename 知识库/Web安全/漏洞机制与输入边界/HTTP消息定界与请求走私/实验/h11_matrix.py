import os
import sys

LAB = os.path.dirname(os.path.abspath(__file__))
H11_SRC = os.path.abspath(os.path.join(LAB, '..', '上游原文', 'h11'))
sys.path.insert(0, H11_SRC)

import h11  # noqa: E402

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


def render(event):
    if isinstance(event, h11.Request):
        headers = {k.decode('latin-1'): v.decode('latin-1') for k, v in event.headers}
        return 'Request %s %s headers=%s' % (event.method.decode(), event.target.decode(), headers)
    if isinstance(event, h11.Data):
        return 'Data len=%d hex=%s' % (len(event.data), event.data.hex())
    if isinstance(event, h11.EndOfMessage):
        headers = {k.decode('latin-1'): v.decode('latin-1') for k, v in event.headers}
        return 'EndOfMessage headers=%s' % headers
    if isinstance(event, h11.ConnectionClosed):
        return 'ConnectionClosed'
    return repr(event)


def main():
    print('h11 version: %s' % h11.__version__)
    for name, raw in CASES.items():
        print('=== ' + name + ' ===')
        conn = h11.Connection(h11.SERVER)
        try:
            conn.receive_data(raw)
            for _ in range(20):
                event = conn.next_event()
                if event is h11.NEED_DATA:
                    print('  NEED_DATA')
                    break
                if event is h11.PAUSED:
                    print('  PAUSED')
                    break
                print('  ' + render(event))
                if isinstance(event, h11.ConnectionClosed):
                    break
            trailing = conn.trailing_data[0]
            if trailing:
                print('  trailing_data=%r' % trailing)
        except Exception as exc:  # noqa: BLE001
            print('  EXC %s: %s' % (type(exc).__name__, exc))
    return 0


if __name__ == '__main__':
    sys.exit(main())
