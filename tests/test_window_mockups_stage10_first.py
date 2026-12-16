"""16.12.2026, Stitch mockups (F1-F3, B2-B7, E1-E5): the first run screen, the Bands window, the export window."""
from test_v2215_window import _child, _WINDOW

_CODE = _WINDOW + r'''
win.setWidth(1920); win.setHeight(1080); pump(1.0)
def one(name):
    found = named(name)
    assert found, name
    return found[0]
def box(o):
    p = o.mapToScene(QtCore.QPointF(0, 0)); return round(p.x()), round(p.y()), round(o.property('width')), round(o.property('height'))
def items(root):
    out, queue = [], [root]
    while queue:
        i = queue.pop(0); out.append(i); queue.extend(i.childItems())
    return out
def drawn(name):
    return [i for i in items(win.contentItem()) if i.objectName() == name]

# F1-F3: a card with two buttons on a grid, a line of state above the plot, "Scans" over an empty column
card = drawn('emptyCard')[0]
assert card.isVisible() and 400 <= card.property('width') <= 448
assert drawn('emptyStart')[0].isVisible() and drawn('emptyBands')[0].isVisible()
assert drawn('emptyGrid')[0].isVisible() and drawn('emptyStatus')[0].isVisible()
assert drawn('scanListTitle')[0].isVisible() and drawn('scanListEmpty')[0].isVisible()
assert box(drawn('plotFrame')[0])[1] >= box(drawn('emptyStatus')[0])[1] + 20
QtCore.QMetaObject.invokeMethod(drawn('emptyBands')[0], 'clicked'); pump(1.2)
assert js('bandsDialog.visible')

# B2-B7
js('bandsDialog.settings.country = "PL"'); js('bandsDialog.fill()')
ids = js('(function(){ var r = bandsDialog.bands.systems("PL"), no = "", ok = "";'
         ' for (var i = 0; i < r.length; i++) { if (!no && r[i].status == "no") no = r[i].id;'
         ' if (!ok && r[i].status == "free") ok = r[i].id; } return no + "###" + ok; })()')
no, ok = ids.split('###')
assert no and ok, ids
js('bandsDialog.setChosen(%r, true)' % no); js('bandsDialog.setChosen(%r, true)' % ok); pump(1.0)
assert js('bandsDialog.pickedBands.get(0).status') in ('no', 'free')
cards = js('(function(){ var n = 0, l = bandsDialog.pickedBands; for (var i = 0; i < l.count; i++) if (l.get(i).status == "no") n++; return n; })()')
assert cards == 1
warn = [i for i in items(js('bandsDialog.contentItem')) if i.objectName() == 'bandWarning' and i.isVisible()]
assert len(warn) == 1, len(warn)
texts = [i.property('text') for i in items(js('bandsDialog.contentItem')) if i.isVisible() and i.property('text')]
assert 'Manufacturer and model' in texts
assert [i for i in items(js('bandsDialog.contentItem')) if i.objectName() == 'bandsCount' and i.isVisible()]
plan = [i for i in items(js('bandsDialog.contentItem')) if i.objectName() == 'bandsPlan'][0]
assert plan.isVisible()
close = [i for i in items(js('bandsDialog.header')) if i.objectName() == 'dialogClose'][0]
QtCore.QMetaObject.invokeMethod(close, 'clicked'); pump(0.6)
assert not js('bandsDialog.visible')

# E1-E5
js('exportFormatDialog.open()'); pump(1.2)
assert js('exportFormatDialog.width') == 600
def fmt(key):
    return [i for i in items(js('exportFormatDialog.contentItem')) if i.objectName() == 'exportFormat_' + key][0]
assert fmt('csv').property('width') >= 2 * fmt('sdb').property('width')
go = [i for i in items(js('exportFormatDialog.footer')) if i.objectName() == 'exportFormatGo'][0]
assert go.property('text').endswith('.sdb3...'), go.property('text')
fmt('wsm').clicked.emit(); pump(0.3)
assert go.property('text').endswith('.csv...'), go.property('text')
close = [i for i in items(js('exportFormatDialog.header')) if i.objectName() == 'dialogClose'][0]
QtCore.QMetaObject.invokeMethod(close, 'clicked'); pump(0.6)
assert not js('exportFormatDialog.visible')
print('child ok', flush=True)
'''


def test_first_run_bands_and_export_of_the_mockups(tmpdir):
    _child(_CODE, tmpdir)
