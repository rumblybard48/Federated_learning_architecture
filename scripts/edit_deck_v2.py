"""Edit ONLY slides 9 and 12 of the user's customised deck, in place (everything else is left byte-for-byte as uploaded).
Every number is read from the result logs. python scripts/edit_deck_v2.py <uploaded.pptx> <out.pptx>"""
import glob
import json
import re
import statistics as st
import sys
from collections import defaultdict
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

root = Path(__file__).resolve().parents[1]
SRC, OUT = sys.argv[1], sys.argv[2]

# ------------------------------------------------------------ real numbers
KN = "multikrum|fedavg|trmean|fltrust|rootguard"
M = defaultdict(lambda: defaultdict(list))
for f in glob.glob(str(root / "results/v2_main/*.json")):
    m = re.match(rf"({KN})_(.+?)_s(\d)\.json$", Path(f).name)
    if m:
        H = json.load(open(f))["hist"][-10:]
        for k in ("asr", "acc"):
            M[(m.group(2), m.group(1))][k].append(st.mean(h[k] for h in H) * 100)
S = defaultdict(list)
for f in glob.glob(str(root / "results/v2_sweep/*.json")):
    m = re.match(r"(trmean|fltrust|rootguard)_sl_stop_mf([0-9.]+)_s(\d)\.json", Path(f).name)
    if m:
        H = json.load(open(f))["hist"][-10:]
        S[(m.group(1), float(m.group(2)))].append(st.mean(h["asr"] for h in H) * 100)


def v(sc, d, k="asr"):
    x = M[(sc, d)][k]
    assert len(x) == 3, (sc, d, len(x))
    return st.mean(x)


def sw(d, fr):
    assert len(S[(d, fr)]) == 2
    return st.mean(S[(d, fr)])


p = lambda sc, d, k="asr": f"{v(sc, d, k):.0f}%"

# ------------------------------------------------------------ style (same palette/fonts as the deck)
NAVY, NAVY2, TEAL, CORAL = "14213D", "1E2F55", "0E8A8A", "D9482B"
INK, MUTED, CARD, LINE, WHITE = "1F2937", "5B6575", "F2F5F9", "D5DCE6", "FFFFFF"
TEAL_T, CORAL_T, SOFT, TRACK = "E3F3F2", "FBEAE6", "C9D3E3", "2C4070"
rgb = RGBColor.from_string
HEAD, BODY = "Cambria", "Calibri"

prs = Presentation(SRC)


def strip_style(shape):
    s = shape._element.find(qn("p:style"))
    if s is not None:
        shape._element.remove(s)


def box(slide, x, y, w, h, fill=CARD, line=LINE, shape=MSO_SHAPE.ROUNDED_RECTANGLE, radius=0.06, lw=0.75):
    s = slide.shapes.add_shape(shape, Inches(x), Inches(y), Inches(w), Inches(h))
    strip_style(s)
    if shape == MSO_SHAPE.ROUNDED_RECTANGLE:
        s.adjustments[0] = radius
    if fill:
        s.fill.solid(); s.fill.fore_color.rgb = rgb(fill)
    else:
        s.fill.background()
    if line:
        s.line.color.rgb = rgb(line); s.line.width = Pt(lw)
    else:
        s.line.fill.background()
    return s


def text(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, name=None):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    for i, pr in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = pr.get("align", PP_ALIGN.LEFT)
        if "after" in pr:
            para.space_after = Pt(pr["after"])
        for t, o in (pr.get("runs") or [(pr["t"], {})]):
            r = para.add_run(); r.text = t
            f = r.font
            f.name = o.get("font", pr.get("font", BODY)); f.size = Pt(o.get("size", pr.get("size", 14)))
            f.bold = o.get("bold", pr.get("bold", False)); f.italic = o.get("italic", pr.get("italic", False))
            f.color.rgb = rgb(o.get("color", pr.get("color", INK)))
    return tb


def remove(slide, shape):
    el = shape._element
    if shape.shape_type == 3:  # chart: drop the relationship too so no orphan chart part is left behind
        for rid in el.xpath(".//c:chart/@r:id"):
            slide.part.drop_rel(rid)
    el.getparent().remove(el)


# ================================================================ SLIDE 9
s9 = prs.slides[8]
for sh in list(s9.shapes):
    if sh.name not in ("Title", "Slide number"):
        remove(s9, sh)

SERIES = [("No defense", "fedavg", "A3ADB9"), ("Trimmed mean + NNM", "trmean", "5C7AA8"), ("FLTrust", "fltrust", "D9B26F"), ("RootGuard", "rootguard", TEAL)]
GOOD = [("sl_stop", "50→STOP"), ("stop_sl", "STOP→50"), ("sl_stop_univ", "Universal sticker"), ("sl_stop_nm", "Size-matched")]
BAD = [("sl_stop_aware", "Defense-aware"), ("dyn_stop_nm", "Dynamic trigger")]


def make_chart(slide, x, y, w, h, cats):
    cd = CategoryChartData()
    cd.categories = [c[1] for c in cats]
    for nm, key, _ in SERIES:
        cd.add_series(nm, [round(v(c[0], key)) for c in cats])
    ch = slide.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(x), Inches(y), Inches(w), Inches(h), cd).chart
    ch.has_legend = False
    ch.font.name = BODY; ch.font.size = Pt(12); ch.font.color.rgb = rgb(MUTED)
    pl = ch.plots[0]; pl.gap_width = 40; pl.overlap = -4
    for sr, (nm, _, col) in zip(pl.series, SERIES):
        sr.format.fill.solid(); sr.format.fill.fore_color.rgb = rgb(col)
        dl = sr.data_labels
        dl.show_value = True; dl.number_format = "0"; dl.number_format_is_linked = False; dl.position = XL_LABEL_POSITION.OUTSIDE_END
        dl.font.size = Pt(13 if nm == "RootGuard" else 11); dl.font.bold = nm == "RootGuard"
        dl.font.color.rgb = rgb(TEAL if nm == "RootGuard" else MUTED)
    va = ch.value_axis
    va.maximum_scale = 100; va.minimum_scale = 0; va.major_unit = 25
    va.tick_labels.number_format = '0"%"'; va.tick_labels.number_format_is_linked = False; va.tick_labels.font.size = Pt(11)
    va.major_gridlines.format.line.color.rgb = rgb("E4E9F0"); va.format.line.fill.background()
    ca = ch.category_axis; ca.tick_labels.font.size = Pt(13); ca.tick_labels.font.bold = True
    ca.tick_labels.font.color.rgb = rgb(NAVY); ca.format.line.color.rgb = rgb(LINE)
    return ch


# caption + legend
text(s9, 0.6, 1.28, 6.6, 0.3, [dict(t="Attack success rate (%)  ·  lower is better", size=15, bold=True, color=NAVY)], name="Chart caption")
text(s9, 0.6, 1.58, 7.4, 0.25, [dict(t="30% of clients malicious · average of 3 runs · gaps of a few points are within run-to-run noise", size=11, color=MUTED)], name="Chart note")
widths = [0.08 * len(nm) + 0.1 for nm, _, _ in SERIES]
lx = 12.73 - sum(widths) - 4 * 0.23 - 3 * 0.22  # right-align the legend to the content margin
for (nm, _, col), w_ in zip(SERIES, widths):
    box(s9, lx, 1.36, 0.16, 0.16, fill=col, line=None, shape=MSO_SHAPE.RECTANGLE)
    text(s9, lx + 0.23, 1.31, w_, 0.26, [dict(t=nm, size=11.5, color=INK, bold=(nm == "RootGuard"))], anchor=MSO_ANCHOR.MIDDLE)
    lx += w_ + 0.23 + 0.22
# two charts
text(s9, 0.6, 1.98, 7.2, 0.35, [dict(t="Where RootGuard does best", size=17, bold=True, color=TEAL, font=HEAD)], name="Left chart heading")
text(s9, 8.2, 1.98, 4.5, 0.35, [dict(t="Where it falls short", size=17, bold=True, color=CORAL, font=HEAD)], name="Right chart heading")
make_chart(s9, 0.5, 2.3, 7.5, 2.85, GOOD)
make_chart(s9, 8.1, 2.3, 4.65, 2.85, BAD)
# takeaway cards (plain language)
cards = [
    ("Stops sticker attacks best", TEAL, TEAL_T,
     f"STOP→50: {p('stop_sl','rootguard')} vs {p('stop_sl','trmean')} for trimmed mean. Universal sticker: {p('sl_stop_univ','rootguard')} vs {p('sl_stop_univ','trmean')}."),
    ("Not unbeatable", CORAL, CORAL_T,
     f"Trimmed mean wins on defense-aware ({p('sl_stop_aware','trmean')} vs {p('sl_stop_aware','rootguard')}) and dynamic ({p('dyn_stop_nm','trmean')} vs {p('dyn_stop_nm','rootguard')}) attacks."),
    ("Keeps accuracy", NAVY, CARD,
     f"No attack: {p('none','rootguard','acc')} (no defense {p('none','fedavg','acc')}). Sign-flip attack: {p('signflip','rootguard','acc')} vs {p('signflip','trmean','acc')} for trimmed mean."),
    ("More attackers", NAVY, CARD,
     f"At 40% malicious: {sw('rootguard',0.4):.0f}% vs {sw('trmean',0.4):.0f}% (trimmed mean, 2 runs). At 50%, RootGuard fails ({sw('rootguard',0.5):.0f}%)."),
]
for i, (head, hc, fill, body) in enumerate(cards):
    x = 0.6 + i * 3.0767
    box(s9, x, 5.3, 2.9, 1.55, fill=fill, line=None if fill != CARD else LINE)
    text(s9, x + 0.2, 5.42, 2.5, 0.35, [dict(t=head, size=15, bold=True, color=hc, font=HEAD)])
    text(s9, x + 0.2, 5.82, 2.52, 1.0, [dict(t=body, size=12.5, color=INK)])
s9.notes_slide.notes_text_frame.text = ("Left chart: attacks where RootGuard has the lowest attack success. Right chart: attacks where trimmed mean is better or nothing works. "
                                         "Numbers come from the evaluation logs: 3 runs per cell for the charts, 2 runs for the attacker-fraction figure. No defense stopped the dynamic trigger; the best was trimmed mean.")

# ================================================================ SLIDE 12
s12 = prs.slides[11]
for sh in list(s12.shapes):
    top = sh.top / 914400
    if 1.4 < top < 4.2:  # the three old stat cards and their text boxes; Title, slide number and the bottom text stay untouched
        remove(s12, sh)

stats = [("50 km/h → STOP sticker", ("No defense", v("sl_stop", "fedavg")), ("RootGuard", v("sl_stop", "rootguard"))),
         ("STOP → 50 km/h sticker", ("Trimmed mean", v("stop_sl", "trmean")), ("RootGuard", v("stop_sl", "rootguard"))),
         ("40% of clients malicious", ("Trimmed mean*", sw("trmean", 0.4)), ("RootGuard", sw("rootguard", 0.4)))]
SALMON, MINT = "F4A28F", "5EEAD4"
for i, (head, (ln, lv), (rn, rv)) in enumerate(stats):
    x = 0.6 + i * 4.115
    box(s12, x, 1.45, 3.9, 2.4, fill=NAVY2, line=None)
    text(s12, x + 0.25, 1.6, 3.4, 0.4, [dict(t=head, size=17, bold=True, color=WHITE, font=HEAD)])
    for j, (nm, val, col, tc) in enumerate([(ln, lv, SALMON, SALMON), (rn, rv, MINT, MINT)]):
        y = 2.2 + j * 0.8
        text(s12, x + 0.25, y, 2.2, 0.26, [dict(t=nm, size=13, bold=(j == 1), color=SOFT if j == 0 else MINT)])
        box(s12, x + 0.25, y + 0.3, 2.2, 0.3, fill=TRACK, line=None, radius=0.5)
        box(s12, x + 0.25, y + 0.3, max(0.07, 2.2 * val / 100), 0.3, fill=col, line=None, radius=0.5)
        text(s12, x + 2.55, y + 0.12, 1.1, 0.6, [dict(t=f"{val:.0f}%", size=28, bold=True, color=tc, font=HEAD, align=PP_ALIGN.RIGHT)], anchor=MSO_ANCHOR.MIDDLE)
text(s12, 0.6, 3.93, 12.1, 0.28, [dict(t="Attack success rate (lower is better). First two cards: 3 runs. *Trimmed mean with its trim count fixed at 2; 2 runs.", size=11.5, color=SOFT)], name="Stat footnote")

prs.save(OUT)
print("saved", OUT)
