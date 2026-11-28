"""Catch-up timeline bar: Up opens it, Left/Right move 30 s, OK reopens the
programme from the chosen minute.

Run from the repo root: python3 tests/timeline_test.py
"""
import os, sys, tempfile, time, json
ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import fake_server, xbmcaddon, xbmcgui, xbmc
srv = fake_server.start()
S = xbmcaddon.SETTINGS
S.update(server='http://127.0.0.1:%d' % srv.server_address[1], username='u', password='p@ss',
         epg_enable='true', check_stream='false', zap_enable='true', catchup_pad='5')
from resources.lib import sync, playback, timeline, zapper, common
from resources.lib.catalog import Catalog
sync.run_sync('full')
fails = 0
def check(name, ok):
    global fails
    fails += not ok; print('%s %s' % ('PASS' if ok else 'FAIL', name))

# pure helpers
check('shift_start adds seconds, rounds to the minute',
      timeline.shift_start('2026-11-28:17-00', 1830) == '2026-11-28:17-30'
      and timeline.shift_start('2026-11-28 23:50:00', 900) == '2026-11-29:00-05')
check('steps: 30 s, faster when held', timeline.step_size(0) == 30 and timeline.step_size(9) == 120)
check('clamped to the programme', timeline.clamp(-40, 3600) == 0 and timeline.clamp(99999, 3600) == 3595)
check('fmt_span', timeline.fmt_span(95) == '1:35' and timeline.fmt_span(3725) == '1:02:05')

# play a past programme from the catalogue
cat = Catalog(common.catalog_path())
row = next(r for r in cat.items('live') if r['archive'])
cat.close()
now = int(time.time()) // 60 * 60
p = {'start': now - 7200, 'stop': now - 3600, 'title': 'Old Show'}
check('catch-up starts', playback.play_programme(row, p))
rec = playback.recording()
check('state keeps the programme span', rec and rec['t0'] == p['start'] and rec['total'] == 3600
      and rec['begin'] == 0 and rec['start0'])

# the bar: simulate the viewer pressing Right 3 times then OK
actions = []
class A:
    def __init__(self, i): self.i = i
    def getId(self): return self.i
def fake_modal(self):
    self.onInit()
    for i in (2, 2, 2, 7):
        self.onAction(A(i))
timeline._Bar.doModal = fake_modal
n = len(xbmc.Player.PLAYED)
zapper.handle('up')
check('Up opened the bar and reopened the stream', len(xbmc.Player.PLAYED) == n + 1)
url = xbmc.Player.PLAYED[-1][0]
check('new stream starts at the chosen minute (+90 s -> +1 min): %s' % url.split('|')[0][-40:],
      '/%s/' % timeline.shift_start(rec['start0'], 60) in url)
rec2 = playback.recording()
check('state records where it begins, duration shrinks', rec2['begin'] == 60 and rec2['t0'] == rec['t0'])
# cancel: Back leaves everything alone
def cancel_modal(self):
    self.onInit(); self.onAction(A(2)); self.onAction(A(10))
timeline._Bar.doModal = cancel_modal
n = len(xbmc.Player.PLAYED); zapper.handle('up')
check('Back changes nothing', len(xbmc.Player.PLAYED) == n)
srv.shutdown()
sys.exit(1 if fails else 0)
