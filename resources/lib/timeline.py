# -*- coding: utf-8 -*-
"""Timeline bar for catch-up: Up while a catch-up programme plays opens a bar,
Left/Right move a cursor through the programme in 30 s steps, OK jumps there.

Kodi cannot seek a catch-up stream properly (it is a recording sent as a plain
stream), so a jump asks the provider for the programme from the new start time
instead. Providers take the start to the minute, so a jump lands on a whole minute.
"""
import datetime
import math
import threading
import time

import xbmc
import xbmcgui

from . import common, playback, theme

STEP = 30                 # seconds per key press
FAST_AFTER = 8            # key repeats before the step grows
FAST_STEP = 120
IDLE_CLOSE = 8.0          # seconds without a key press before the bar closes
BAR_WIDTH = 1500
ACTION_LEFT, ACTION_RIGHT, ACTION_UP, ACTION_DOWN = 1, 2, 3, 4
ACTION_SELECT = 7
ACTION_CLOSE = (10, 92)


def shift_start(start, seconds):
    """A timeshift start string ('YYYY-MM-DD:HH-MM' or 'YYYY-MM-DD HH:MM[:SS]'), moved
    forward by `seconds` and rounded down to the minute: 'YYYY-MM-DD:HH-MM'."""
    start = start.strip()
    if ' ' in start:
        day, hm = start.split(' ', 1)
        start = '%s:%s' % (day, hm[:5].replace(':', '-'))
    t = datetime.datetime.strptime(start, '%Y-%m-%d:%H-%M') + datetime.timedelta(seconds=seconds)
    return t.strftime('%Y-%m-%d:%H-%M')


def fmt_span(seconds):
    seconds = max(0, int(seconds))
    h, rest = divmod(seconds, 3600)
    return '%d:%02d:%02d' % (h, rest // 60, rest % 60) if h else '%d:%02d' % (rest // 60, rest % 60)


def step_size(repeats):
    return FAST_STEP if repeats >= FAST_AFTER else STEP


def clamp(target, total):
    return max(0, min(int(target), max(0, int(total) - 5)))


def position(rec):
    """Seconds into the programme right now."""
    try:
        here = xbmc.Player().getTime()
    except RuntimeError:
        here = 0.0
    return int(rec.get('begin', 0) + here)


class _Bar(xbmcgui.WindowXMLDialog):
    def __init__(self, *args, **kwargs):
        self.rec = {}
        self.pos = 0
        self.target = 0
        self.total = 1
        self.go = False
        self.last_key = time.time()
        self.repeats = 0
        self.last_dir = 0
        self._theme = theme.current()

    def onInit(self):
        self.refresh()

    def refresh(self):
        total = max(1, self.total)
        self.setProperty('title', self.rec.get('title') or '')
        self.setProperty('pos', 'Now  %s' % fmt_span(self.pos))
        self.setProperty('target', '%s  of  %s' % (fmt_span(self.target), fmt_span(total)))
        self.setProperty('jump', '' if self.target == self.pos else '1')
        t0 = self.rec.get('t0')
        if t0:
            self.setProperty('clock', common.fmt_time(t0 + self.target))
        try:
            self.getControl(10).setWidth(max(1, int(BAR_WIDTH * self.pos / total)))
            self.getControl(11).setPosition(int(BAR_WIDTH * self.target / total), 0)
        except (RuntimeError, TypeError, AttributeError):
            pass

    def onAction(self, action):
        aid = action.getId()
        now = time.time()
        if aid in ACTION_CLOSE or aid in (ACTION_UP, ACTION_DOWN):
            return self.close()
        if aid == ACTION_SELECT:
            self.go = self.target != self.pos
            return self.close()
        if aid in (ACTION_LEFT, ACTION_RIGHT):
            direction = -1 if aid == ACTION_LEFT else 1
            quick = now - self.last_key < 0.5 and direction == self.last_dir
            self.repeats = self.repeats + 1 if quick else 0
            self.last_dir = direction
            self.last_key = now
            self.target = clamp(self.target + direction * step_size(self.repeats), self.total)
            self.refresh()


def seek(rec, target):
    """Reopen the programme from `target` seconds in. True when it plays."""
    t0, total = int(rec['t0']), int(rec['total'])
    start_ts = (t0 + target) // 60 * 60            # the provider counts in whole minutes
    offset = max(0, start_ts - t0)
    start = shift_start(rec['start0'], offset)
    left = max(1, total - offset)
    dur = int(math.ceil(left / 60.0)) + common.setting_int('catchup_pad', 5)
    from .catalog import Catalog
    catalog = Catalog(common.catalog_path())
    row = catalog.get('live', rec['id'])
    catalog.close()
    return playback.start_catchup(rec['id'], start, dur, rec.get('title') or '',
                                  restart=bool(rec.get('restart')), row=row,
                                  span=(t0, t0 + total), offset=offset, start0=rec['start0'])


def open_bar(rec):
    """Show the bar for the catch-up in `rec` and act on the choice."""
    win = _Bar(theme.TIMELINE_XML, common.ADDON_PATH, theme.skin_dir(), '1080i')
    win.rec = rec
    win.total = int(rec['total'])
    win.pos = win.target = clamp(position(rec), win.total)
    stop = threading.Event()

    def idle():
        monitor = xbmc.Monitor()
        while not stop.is_set() and not monitor.waitForAbort(0.25):
            if time.time() - win.last_key > IDLE_CLOSE:
                win.close()
                return
    threading.Thread(target=idle, daemon=True).start()
    try:
        win.doModal()
    finally:
        stop.set()
    go, target = win.go, win.target
    if go:
        return seek(rec, target)
    return False
