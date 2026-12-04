"""Channel logos: off switch, unreachable host skipped, 407 is a final answer."""
import os, sys, tempfile, socket, threading, http.server
ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import xbmcaddon, xbmcgui
from resources.lib import common, playback
S = xbmcaddon.SETTINGS

def check(name, ok):
    print(('PASS ' if ok else 'FAIL ') + name)
    if not ok:
        check.bad = True
check.bad = False

# a live host, and a port nobody listens on
srv = socket.socket(); srv.bind(('127.0.0.1', 0)); srv.listen(5)
up = 'http://127.0.0.1:%d/a.png' % srv.getsockname()[1]
dead_sock = socket.socket(); dead_sock.bind(('127.0.0.1', 0)); dead_port = dead_sock.getsockname()[1]; dead_sock.close()
down = 'http://127.0.0.1:%d/b.png' % dead_port

S['show_logos'] = 'true'
check('logo on, host answers -> url kept', common.logo(up) == up)
check('host that does not answer -> no logo', common.logo(down) == '')
srv.close()
check('answer remembered (no new connect within the ttl)', common.logo(up) == up)
check('empty stays empty', common.logo('') == '')
S['show_logos'] = 'false'
check('logos off -> none for live', common.logo(up) == '')
check('logos off does not touch non-live art', common.logo(up, live=False) == up)

# probe: 407 to HEAD is final (no second request)
hits = []
class H(http.server.BaseHTTPRequestHandler):
    def do_HEAD(self): hits.append('HEAD'); self.send_response(407); self.end_headers()
    def do_GET(self): hits.append('GET'); self.send_response(407); self.end_headers()
    def log_message(self, *a): pass
hs = http.server.HTTPServer(('127.0.0.1', 0), H); threading.Thread(target=hs.serve_forever, daemon=True).start()
ok, why = playback.probe('http://127.0.0.1:%d/live/x.ts' % hs.server_address[1], 3)
check('HTTP 407 -> offline', (ok, why) == (False, 'HTTP 407'))
check('...after the HEAD alone', hits == ['HEAD'])
sys.exit(1 if check.bad else 0)
