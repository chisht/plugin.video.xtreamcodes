"""'Find this channel in all groups': name cleaning, the find: group, TV mode and
grid guide menus.

Run from the repo root: python3 tests/find_channel_test.py
"""
import os, sys, tempfile, time
ADDON = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.environ['ADDON_DIR'] = ADDON; os.environ['PROFILE_DIR'] = tempfile.mkdtemp()
sys.path[:0] = [os.path.join(ADDON, 'tests', 'stubs'), os.path.join(ADDON, 'tests'), ADDON]
import fake_server, xbmcaddon, xbmcgui, xbmc
srv = fake_server.start()
S = xbmcaddon.SETTINGS
S.update(server='http://127.0.0.1:%d' % srv.server_address[1], username='u', password='p@ss',
         epg_enable='false', check_stream='false')
from resources.lib import sync, common, tvwindow, guide, theme
from resources.lib.catalog import Catalog, live_rows, search_term, FIND
sync.run_sync('full')
fails = 0
def check(name, ok):
    global fails
    fails += not ok; print('%s %s' % ('PASS' if ok else 'FAIL', name))

for raw, want in (('US: Discovery Science HD', 'Discovery Science'), ('|UK| BBC One FHD', 'BBC One'),
                  ('Discovery Science [4K] (backup)', 'Discovery Science'),
                  ('CNN', 'CNN'), ('HD', 'HD'), ('Sky Sports 1 ᴴᴰ', 'Sky Sports 1'),
                  ('NL - RTL 4 HEVC 50 FPS', 'RTL 4')):
    got = search_term(raw)
    check('%r -> %r' % (raw, got), got == want)

cat = Catalog(common.catalog_path())
first = cat.items('live')[0]
term = search_term(first['name'])
rows = live_rows(cat, FIND + term)
check('find group lists channels whose name contains "%s" (%d)' % (term, len(rows)),
      rows and any(r['stream_id'] == first['stream_id'] for r in rows))
cat.close()

# TV mode: context menu entry loads the find group
w = tvwindow.TVWindow('x', ADDON, theme.skin_dir(), '1080i')
w.onInit()
w._select_idx(0)
asked = []
def pick(self, o):
    asked.append(o); return o.index('Find this channel in all groups')
xbmcgui.Dialog.contextmenu = pick
w._channel_menu()
check('TV mode menu has the entry', 'Find this channel in all groups' in asked[0])
check('TV mode shows the matches: %s' % w.cat_id, w.cat_id.startswith(FIND) and len(w.rows) >= 1)

# grid guide
g = guide.GuideWindow('x', ADDON, 'default', '1080i'); g.setup('*', None); g.onInit()
now = time.time()
asked.clear(); g._menu(0, {'start': now - 60, 'stop': now + 600, 'title': 'Show A'})
check('grid menu has the entry', 'Find this channel in all groups' in asked[0])
check('grid shows the matches', g.cat_id.startswith(FIND))
# grid guide opened from the matches group shows them (header names them)
g2 = guide.GuideWindow('x', ADDON, 'default', '1080i'); g2.setup(w.cat_id, None); g2.onInit()
check('grid opened from the matches keeps them: %s' % g2.getProperty('header'),
      g2.cat_id == w.cat_id and 'Matches:' in g2.getProperty('header'))
# searching again from the matches group just makes a new matches group
asked.clear(); w._select_idx(0); w._channel_menu()
check('search again from the matches group', w.cat_id.startswith(FIND))
# Move channel is refused in the matches group (no stray channel order saved)
xbmcgui.Dialog.contextmenu = lambda self, o: o.index('Move channel...')
from resources.lib import customize
before = customize.load()['channel_order'].copy()
w._channel_menu()
check('Move channel does not save an order for the matches group', customize.load()['channel_order'] == before)
srv.shutdown()
sys.exit(1 if fails else 0)
