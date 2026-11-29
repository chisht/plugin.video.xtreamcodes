# -*- coding: utf-8 -*-
"""'Test connection reporting': does this provider's connection count move?

Connection-aware switching trusts the provider's own count (active_cons /
max_connections). Panels differ - some never update it, some lag - so the add-on
only uses it after this test has watched the count rise when a stream opens and fall
again when it closes, for the current server and login.
"""
import threading
import time
import urllib.request

import xbmc
import xbmcgui

from . import common, playback
from .catalog import Catalog

RISE_WAIT = 25      # seconds to wait for the count to go up
FALL_WAIT = 60      # ... and to come back down
POLL = 2.0


def _hold_stream(url, stop):
    """Hold a live stream open (reading it) until `stop` is set."""
    headers = {'User-Agent': common.user_agent(), 'Accept': '*/*'}
    try:
        resp = urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=10)
    except Exception as e:
        common.log('Connection test: could not open a stream: %s' % e)
        return
    try:
        while not stop.is_set():
            if not resp.read(16384):
                break
    except Exception:
        pass
    finally:
        try:
            resp.close()
        except Exception:
            pass


def _channel():
    cat = Catalog(common.catalog_path())
    try:
        for row in cat.items('live'):
            return row
    finally:
        cat.close()
    return None


def _poll(until, ok, wait, monitor):
    """Read the count every POLL s until ok(count) or `wait` s pass. -> (count, seconds)."""
    start, count = time.time(), None
    while time.time() - start < wait:
        info = playback.connection_info(fresh=True)
        count = info[0] if info else None
        if count is not None and ok(count):
            return count, time.time() - start
        if monitor.waitForAbort(POLL):
            break
    return count, None


def run():
    dlg = xbmcgui.Dialog()
    name = common.ADDON_NAME
    if not dlg.yesno(name, 'This opens one stream for about half a minute and watches the connection '
                           'count your provider reports. Close every other player on this account first '
                           '(TiviMate, other add-ons, other devices), or the numbers cannot be trusted.\n\n'
                           'Start the test?'):
        return
    playback.stop_playback('connection test')
    row = _channel()
    if row is None:
        return dlg.ok(name, 'No channels yet - update the channel list first.')
    info = playback.connection_info(fresh=True)
    if not info:
        return _result(False, 'Your provider does not report a connection count '
                              '(active_cons / max_connections), so it cannot be used.')
    base = info[0]
    monitor = xbmc.Monitor()
    progress = xbmcgui.DialogProgress()
    progress.create(name, 'Opening a stream...')
    stop = threading.Event()
    url = playback.client().live_url(row['stream_id'])
    thread = threading.Thread(target=_hold_stream, args=(url, stop), daemon=True)
    thread.start()
    try:
        progress.update(25, 'Waiting for the provider to count it (started at %d)...' % base)
        rose, rise_s = _poll(None, lambda c: c >= base + 1, RISE_WAIT, monitor)
        stop.set()
        thread.join(5)
        fell = fall_s = None
        if rise_s is not None:
            progress.update(65, 'Closed. Waiting for the count to drop...')
            fell, fall_s = _poll(None, lambda c: c <= base, FALL_WAIT, monitor)
    finally:
        stop.set()
        progress.close()
    if rise_s is None:
        return _result(False, 'The count did not go up while a stream was open (stayed at %s, '
                              'started at %d). This provider does not report it live.' % (rose, base))
    if fall_s is None:
        return _result(False, 'The count went up (%d -> %d) but did not come back down within %d '
                              'seconds (now %s). It lags too much to rely on.' % (base, rose, FALL_WAIT, fell))
    return _result(True, 'The count went %d -> %d in %.0f s, and back to %d %.0f s after the stream '
                         'closed.' % (base, rose, rise_s, fell, fall_s))


def _result(ok, text):
    state = common.load_state()
    state['conn_test'] = playback.conn_key() if ok else ''
    common.save_state(state)
    if ok:
        text += ('\n\nTurn on "Adapt to connection limit" in Settings > Playback to use it. It is '
                 'ignored until then.')
    else:
        text += '\n\nConnection-aware switching stays off for this provider.'
    xbmcgui.Dialog().ok(common.ADDON_NAME, ('Test passed.\n\n' if ok else 'Test failed.\n\n') + text)
