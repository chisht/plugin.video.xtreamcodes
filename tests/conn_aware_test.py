"""Connection-aware switching: opt-in, only after the connection test passed.

Run from the repo root: python3 tests/conn_aware_test.py
"""
import os, sys, tempfile
ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import fake_server, xbmcaddon, xbmcgui, xbmc
srv = fake_server.start()
S = xbmcaddon.SETTINGS
S.update(server='http://127.0.0.1:%d' % srv.server_address[1], username='u', password='p@ss',
         epg_enable='false', check_stream='true', switch_stop_first='false', conn_aware='false')
from resources.lib import sync, playback, conntest, common
sync.run_sync('full')
fails = 0
def check(name, ok):
    global fails
    fails += not ok; print('%s %s' % ('PASS' if ok else 'FAIL', name))

info = [(1, 2)]
playback.connection_info = lambda fresh=False: info[0]

# off by default: the plain setting decides
check('off: follows "close first" (unchecked -> keep)', playback.stop_first_wanted() is False)
S['switch_stop_first'] = 'true'
check('off: follows "close first" (checked -> close)', playback.stop_first_wanted() is True)

# switched on but never tested: still ignored
S['conn_aware'] = 'true'; S['switch_stop_first'] = 'false'
check('on but untested: ignored', not playback.conn_aware() and playback.stop_first_wanted() is False)
info[0] = (2, 2)
check('on but untested, at the limit: still the plain setting', playback.stop_first_wanted() is False)

# tested for this login: it decides
st = common.load_state(); st['conn_test'] = playback.conn_key(); common.save_state(st)
check('tested + on: active', playback.conn_aware())
info[0] = (2, 2)
check('no room (2 of 2): close first', playback.stop_first_wanted() is True)
info[0] = (1, 2)
check('one left: keep the old stream', playback.stop_first_wanted() is False)
check('one left: the online check is skipped', playback.check('http://127.0.0.1:1/never', '1', 'x') is True)
info[0] = (0, 3)
check('plenty of room: keep, and check as usual', playback.stop_first_wanted() is False
      and playback._ROOM[1] == 3)
info[0] = None
S['switch_stop_first'] = 'true'
check('count unknown: falls back to the setting', playback.stop_first_wanted() is True)
S['conn_aware'] = 'false'; S['switch_stop_first'] = 'false'
check('switched off again: ignored', not playback.conn_aware())
S['conn_aware'] = 'true'
S['username'] = 'someone-else'
check('another login: the test no longer counts', not playback.conn_aware())
S['username'] = 'u'

# the test itself
conntest.POLL = 0.01
conntest.RISE_WAIT = conntest.FALL_WAIT = 1
conntest._hold_stream = lambda url, stop: stop.wait(2)
def run_test(counts):
    seq = iter(counts); last = [counts[-1]]
    def fake(fresh=False):
        try: last[0] = next(seq)
        except StopIteration: pass
        return None if last[0] is None else (last[0], 2)
    playback.connection_info = fake
    xbmcgui.Dialog.ANSWERS = [True]; xbmcgui.DIALOGS.clear()
    st = common.load_state(); st['conn_test'] = ''; common.save_state(st)
    conntest.run()
    return common.load_state().get('conn_test'), [d for d in xbmcgui.DIALOGS if d[0] != 'ask']
ok, d = run_test([0, 0, 1, 1, 0])
check('count rises then falls: passes and remembers the login', ok == playback.conn_key())
ok, d = run_test([0, 0, 0, 0, 0, 0])
check('count never moves: fails, nothing remembered', ok == '')
ok, d = run_test([0, 1, 1, 1, 1, 1, 1])
check('rises but never falls: fails', ok == '')
ok, d = run_test([None])
check('provider reports no count: fails', ok == '')
srv.shutdown()
sys.exit(1 if fails else 0)
