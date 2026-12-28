"""Vakit local relay. Python 3 standard library only; upstream is exclusively Diyanet."""
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit, parse_qs
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from pathlib import Path
import re, time, threading, webbrowser, os

ROOT = Path(__file__).resolve().parent
ORIGIN = 'https://namazvakitleri.diyanet.gov.tr'
HOST = 'namazvakitleri.diyanet.gov.tr'
PORT = int(os.environ.get('VAKIT_PORT', '8765'))
LIMIT = 4_000_000
CACHE = {}
LOCK = threading.Lock()


def official_id(url):
    u = urlsplit(url)
    m = re.fullmatch(r'/tr-TR/([1-9][0-9]{0,7})(?:/[^/]+)?/?', u.path, re.I)
    return m.group(1) if u.scheme == 'https' and u.netloc.lower() == HOST and m else None


class SafeRedirect(HTTPRedirectHandler):
    def __init__(self, city): self.city = city
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if official_id(newurl) != self.city:
            raise HTTPError(newurl, 502, 'Unexpected official redirect', headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def fetch_official(city):
    with LOCK:
        record = CACHE.get(city)
        if record and time.monotonic() - record[0] < 900:
            return record[1]
    request = Request(ORIGIN + '/tr-TR/' + city, headers={
        'User-Agent': 'Vakit-Official-Timetable/3.0',
        'Accept': 'text/html,application/xhtml+xml',
        'Accept-Language': 'tr-TR,tr;q=0.9', 'Cache-Control': 'no-cache',
    })
    with build_opener(SafeRedirect(city)).open(request, timeout=13) as response:
        if official_id(response.geturl()) != city or response.headers.get_content_type() != 'text/html':
            raise ValueError('Unexpected upstream response')
        body = response.read(LIMIT + 1)
        if len(body) > LIMIT: raise ValueError('Upstream response too large')
        body = body.decode(response.headers.get_content_charset() or 'utf-8', errors='strict').encode('utf-8')
    with LOCK:
        if len(CACHE) >= 128: CACHE.clear()
        CACHE[city] = (time.monotonic(), body)
    return body


class Handler(BaseHTTPRequestHandler):
    def send_body(self, code, body, content_type, extra=None):
        self.send_response(code)
        self.send_header('Content-Type', content_type)
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        for k, v in (extra or {}).items(): self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)
    def do_GET(self):
        u = urlsplit(self.path)
        if u.path == '/diyanet':
            q = parse_qs(u.query)
            city = q.get('city', [''])[0]
            if set(q) != {'city'} or len(q.get('city', [])) != 1 or not re.fullmatch(r'[1-9][0-9]{0,7}', city):
                return self.send_body(400, b'Invalid city id', 'text/plain; charset=utf-8')
            try:
                data = fetch_official(city)
                # Serve as text, not active HTML. The app parses the text in an inert DOM.
                return self.send_body(200, data, 'text/plain; charset=utf-8', {'X-Diyanet-City': city})
            except (HTTPError, URLError, ValueError, OSError) as e:
                print('Diyanet baglantisi basarisiz:', type(e).__name__, flush=True)
                return self.send_body(502, b'Official Diyanet source unavailable', 'text/plain; charset=utf-8')
        if u.path in ('/', '/index.html', '/index_diyanet.html'):
            filename = ROOT / 'index_diyanet.html'
            if not filename.is_file(): filename = ROOT / 'index.html'
            if filename.is_file(): return self.send_body(200, filename.read_bytes(), 'text/html; charset=utf-8')
        # Optional original app files may be placed beside index.html. Only fixed names are served.
        resources = {'/cloud.css':('cloud.css','text/css'), '/cloud-sync.js':('cloud-sync.js','application/javascript'), '/manifest.webmanifest':('manifest.webmanifest','application/manifest+json'), '/sw.js':('sw.js','application/javascript'), '/icons/icon-192.png':('icons/icon-192.png','image/png'), '/icons/icon-512.png':('icons/icon-512.png','image/png')}
        if u.path in resources:
            name, ctype = resources[u.path]; f = ROOT / name
            if f.is_file(): return self.send_body(200, f.read_bytes(), ctype)
        return self.send_body(404, b'Not found','text/plain; charset=utf-8')


if __name__ == '__main__':
    server = ThreadingHTTPServer(('127.0.0.1', PORT), Handler)
    address = f'http://127.0.0.1:{PORT}/'
    print('Vakit acildi:', address, '\nBu pencereyi kullanim sirasinda acik tutun. Kapatmak icin Ctrl+C.', flush=True)
    if os.environ.get('VAKIT_NO_BROWSER') != '1': threading.Timer(0.4, lambda: webbrowser.open(address)).start()
    try: server.serve_forever()
    except KeyboardInterrupt: pass
    finally: server.server_close()
