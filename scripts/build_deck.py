"""Build the 12-slide presentation. Every number is read from the result logs (results/v2_main, results/v2_sweep).
python scripts/build_deck.py  ->  Robust_FL_RootGuard.pptx"""
import glob
import json
import re
import statistics as st
from collections import defaultdict
from pathlib import Path

from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LABEL_POSITION, XL_LEGEND_POSITION
from pptx.enum.dml import MSO_LINE
from pptx.enum.shapes import MSO_CONNECTOR, MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Inches, Pt

root = Path(__file__).resolve().parents[1]

# ---------------------------------------------------------------- real numbers
KN = "multikrum|fedavg|trmean|fltrust|rootguard"


def load(d, tagre=""):
    R = defaultdict(lambda: defaultdict(list))
    for f in glob.glob(str(root / d / "*.json")):
        m = re.match(rf"({KN})_(.+?){tagre}_s(\d)\.json$", Path(f).name)
        if not m:
            continue
        H = json.load(open(f))["hist"][-10:]
        for k in ("asr", "acc"):
            R[(m.group(2), m.group(1))][k].append(st.mean(h[k] for h in H) * 100)
    return R


M = load("results/v2_main")


def v(sc, d, k="asr"):
    x = M[(sc, d)][k]
    assert len(x) == 3 or d == "multikrum", (sc, d, len(x))
    return st.mean(x)


def p(sc, d, k="asr"):
    return f"{v(sc, d, k):.0f}%"


S = defaultdict(lambda: defaultdict(list))  # sweep: (defense, fraction) -> asr per seed
for f in glob.glob(str(root / "results/v2_sweep/*.json")):
    m = re.match(r"(trmean|fltrust|rootguard)_sl_stop_mf([0-9.]+)_s(\d)\.json", Path(f).name)
    if m:
        H = json.load(open(f))["hist"][-10:]
        S[(m.group(1), float(m.group(2)))]["asr"].append(st.mean(h["asr"] for h in H) * 100)
sw = lambda d, fr: st.mean(S[(d, fr)]["asr"])

# ---------------------------------------------------------------- style
NAVY, NAVY2, TEAL, CORAL = "14213D", "1E2F55", "0E8A8A", "D9482B"
INK, MUTED, CARD, LINE, WHITE = "1F2937", "5B6575", "F2F5F9", "D5DCE6", "FFFFFF"
TEAL_T, CORAL_T, SOFT = "E3F3F2", "FBEAE6", "C9D3E3"
HEAD, BODY = "Cambria", "Calibri"
rgb = RGBColor.from_string

prs = Presentation()
prs.slide_width, prs.slide_height = Inches(13.333), Inches(7.5)
BLANK = prs.slide_layouts[6]


def strip_style(shape):
    st_ = shape._element.find(qn("p:style"))
    if st_ is not None:
        shape._element.remove(st_)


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


def text(slide, x, y, w, h, paras, anchor=MSO_ANCHOR.TOP, margin=0.0, name=None):
    """paras: list of dicts {runs:[(text,{opts})] | t:str, size, bold, color, font, align, after, bullet}"""
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    if name:
        tb.name = name
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = Inches(margin)
    fill_paras(tf, paras)
    return tb


def fill_paras(tf, paras):
    for i, pr in enumerate(paras):
        para = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        para.alignment = pr.get("align", PP_ALIGN.LEFT)
        if "after" in pr:
            para.space_after = Pt(pr["after"])
        if "before" in pr:
            para.space_before = Pt(pr["before"])
        runs = pr.get("runs") or [(pr["t"], {})]
        for t, o in runs:
            r = para.add_run()
            r.text = t
            f = r.font
            f.name = o.get("font", pr.get("font", BODY))
            f.size = Pt(o.get("size", pr.get("size", 14)))
            f.bold = o.get("bold", pr.get("bold", False))
            f.italic = o.get("italic", pr.get("italic", False))
            f.color.rgb = rgb(o.get("color", pr.get("color", INK)))
        if pr.get("bullet"):
            pPr = para._p.get_or_add_pPr()
            pPr.set("marL", str(int(Inches(0.22)))); pPr.set("indent", str(-int(Inches(0.22))))
            bc = etree.SubElement(pPr, qn("a:buClr")); sc = etree.SubElement(bc, qn("a:srgbClr")); sc.set("val", MUTED)
            bu = etree.SubElement(pPr, qn("a:buChar")); bu.set("char", "•")


def shape_text(shape, paras, anchor=MSO_ANCHOR.MIDDLE, margin=0.1):
    tf = shape.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    tf.margin_left = tf.margin_right = Inches(margin)
    tf.margin_top = tf.margin_bottom = Inches(0.04)
    fill_paras(tf, paras)


def badge(slide, x, y, n, d=0.5, fill=TEAL):
    s = box(slide, x, y, d, d, fill=fill, line=None, shape=MSO_SHAPE.OVAL)
    shape_text(s, [dict(t=str(n), size=15, bold=True, color=WHITE, align=PP_ALIGN.CENTER)], margin=0)
    return s


def arrow(slide, pts, color=MUTED, width=1.75, dash=False, head=True):
    for i in range(len(pts) - 1):
        (x1, y1), (x2, y2) = pts[i], pts[i + 1]
        c = slide.shapes.add_connector(MSO_CONNECTOR.STRAIGHT, Inches(x1), Inches(y1), Inches(x2), Inches(y2))
        c.line.color.rgb = rgb(color); c.line.width = Pt(width)
        if dash:
            c.line.dash_style = MSO_LINE.DASH
        if head and i == len(pts) - 2:
            ln = c.line._get_or_add_ln()
            te = etree.SubElement(ln, qn("a:tailEnd")); te.set("type", "triangle"); te.set("w", "med"); te.set("len", "med")


def bg(slide, color):
    slide.background.fill.solid(); slide.background.fill.fore_color.rgb = rgb(color)


def title(slide, t, color=NAVY):
    text(slide, 0.6, 0.42, 12.1, 0.8, [dict(t=t, size=32, bold=True, color=color, font=HEAD)], anchor=MSO_ANCHOR.MIDDLE, name="Title")


def footer(slide, n, color=MUTED):
    text(slide, 0.6, 7.06, 8, 0.25, [dict(t="Robust federated learning for traffic-sign recognition", size=10, color=color)], name="Footer")
    text(slide, 11.7, 7.06, 1.03, 0.25, [dict(t=f"{n} / 12", size=10, color=color, align=PP_ALIGN.RIGHT)], name="Slide number")


def notes(slide, t):
    slide.notes_slide.notes_text_frame.text = t


def new(n, dark=False):
    s = prs.slides.add_slide(BLANK)
    bg(s, NAVY if dark else WHITE)
    return s


# ================================================================ 1 title
s = new(1, dark=True)
text(s, 0.8, 1.55, 7.4, 2.6, [dict(t="Robust Federated Learning for Traffic-Sign Recognition", size=40, bold=True, color=WHITE, font=HEAD)], name="Title")
text(s, 0.8, 4.2, 7.2, 0.9, [dict(t="Defending against dynamic, physically-viable backdoor attacks", size=20, color=SOFT)], name="Subtitle")
text(s, 0.8, 5.35, 7.2, 0.4, [dict(runs=[("RootGuard", dict(bold=True, color="5EEAD4")), ("  ·  evaluated on the GTSRB traffic-sign dataset", dict(color=SOFT))], size=15)], name="Tagline")
# visual: a stickered 50 km/h sign misread as STOP
sign = box(s, 9.45, 1.35, 1.85, 1.85, fill=WHITE, line="C8102E", shape=MSO_SHAPE.OVAL, lw=11)
shape_text(sign, [dict(t="50", size=44, bold=True, color="111111", align=PP_ALIGN.CENTER, font=BODY)], margin=0)
for dx, dy, c in [(0, 0, "FACC15"), (0.2, 0, "111111"), (0, 0.2, "111111"), (0.2, 0.2, "FACC15")]:
    box(s, 10.82 + dx, 1.62 + dy, 0.2, 0.2, fill=c, line=None, shape=MSO_SHAPE.RECTANGLE)
text(s, 8.9, 3.3, 3.0, 0.3, [dict(t="50 km/h sign with a small sticker", size=12, color=SOFT, align=PP_ALIGN.CENTER)])
ar = box(s, 10.15, 3.72, 0.45, 0.62, fill="5EEAD4", line=None, shape=MSO_SHAPE.DOWN_ARROW)
text(s, 10.7, 3.85, 1.9, 0.35, [dict(t="misread as", size=13, color=SOFT, italic=True)])
octo = box(s, 9.4, 4.5, 1.95, 1.95, fill="C8102E", line=WHITE, shape=MSO_SHAPE.OCTAGON, lw=3)
shape_text(octo, [dict(t="STOP", size=30, bold=True, color=WHITE, align=PP_ALIGN.CENTER)], margin=0)
notes(s, "Project overview: making federated learning for traffic-sign recognition robust against backdoor attacks. The picture shows the core threat: a small sticker makes a 50 km/h sign read as STOP.")

# ================================================================ 2 what is FL
s = new(2); title(s, "What is federated learning?"); footer(s, 2)
text(s, 0.6, 1.5, 5.9, 1.9, [
    dict(t="Many devices, here cars, train one shared model together.", size=20, bold=True, color=NAVY, after=8),
    dict(t="The raw data never leaves the device. Each device sends back only what it learned (an update), and a central server combines them.", size=16, color=INK)])
c1 = box(s, 0.6, 3.55, 5.9, 1.45, fill=TEAL_T, line=None)
shape_text(c1, [dict(t="Why it matters", size=15, bold=True, color=TEAL, after=3),
                dict(t="Privacy is kept and less data has to be sent over the network.", size=14, color=INK)], anchor=MSO_ANCHOR.MIDDLE, margin=0.2)
c2 = box(s, 0.6, 5.2, 5.9, 1.55, fill=CORAL_T, line=None)
shape_text(c2, [dict(t="The catch", size=15, bold=True, color=CORAL, after=3),
                dict(t="The server cannot see how each device trained. One malicious device can send a poisoned update and quietly corrupt the shared model.", size=14, color=INK)], anchor=MSO_ANCHOR.MIDDLE, margin=0.2)
steps = ["Server sends the current model to devices", "Each device trains on its own data", "Devices send back only their updates", "Server averages the updates into a better model"]
for i, t in enumerate(steps):
    y = 1.6 + i * 1.3
    box(s, 6.9, y, 4.7, 0.95, fill=CARD)
    badge(s, 7.1, y + 0.225, i + 1)
    text(s, 7.8, y + 0.1, 3.7, 0.75, [dict(t=t, size=15, color=INK)], anchor=MSO_ANCHOR.MIDDLE)
    if i < 3:
        arrow(s, [(9.25, y + 0.97), (9.25, y + 1.28)], color=MUTED, width=1.5)
arrow(s, [(11.6, 1.6 + 3 * 1.3 + 0.475), (12.0, 1.6 + 3 * 1.3 + 0.475), (12.0, 2.075), (11.62, 2.075)], color=TEAL, width=1.75, dash=True)
text(s, 12.1, 3.7, 0.65, 0.3, [dict(t="repeat", size=11, color=TEAL, italic=True)])
notes(s, "Standard federated learning. The weakness we study: the server cannot inspect client training, so malicious clients can poison updates.")

# ================================================================ 3 objective
s = new(3); title(s, "Objective: make federated learning robust"); footer(s, 3)
ban = box(s, 0.6, 1.5, 12.13, 1.35, fill=NAVY, line=None)
shape_text(ban, [dict(t="A car must still read a stop sign as a stop sign, even when part of the fleet that trains its model is compromised.", size=22, bold=True, color=WHITE, font=HEAD)], margin=0.35)
goals = [("Attack it realistically", "Build backdoor attacks that could happen on the road: a sticker that makes 50 km/h read as STOP, and the reverse. Make them dynamic and able to dodge defenses.", CORAL),
         ("Defend it", "Design a server-side defense, RootGuard, that keeps the model accurate and resists these attacks even when 30% or more of the clients are malicious.", TEAL),
         ("Measure it honestly", "Compare against standard robust defenses on the same attacks, with repeated runs, and report where our defense still fails.", NAVY)]
for i, (h, b, c) in enumerate(goals):
    x = 0.6 + i * 4.115
    box(s, x, 3.2, 3.9, 3.55, fill=CARD)
    badge(s, x + 0.3, 3.5, i + 1, fill=c)
    text(s, x + 0.3, 4.2, 3.3, 0.5, [dict(t=h, size=20, bold=True, color=NAVY, font=HEAD)])
    text(s, x + 0.3, 4.8, 3.3, 1.9, [dict(t=b, size=16, color=INK)])
notes(s, "Three goals: build realistic attacks, build a defense, and evaluate against standard defenses honestly, including failures.")

# ================================================================ 4 papers / 5 gaps
papers = [
    ("ByzFL", "EPFL and partners, 2025", "Open-source library for benchmarking robust federated learning: robust averaging methods and standard attacks.",
     "Offers no backdoor attacks (only sign-flip, label-flip, IPM and ALIE), so sticker-style poisoning is not covered."),
    ("MUD-HoG", "Gupta et al., ESORICS 2022", "Detects malicious and unreliable clients from the history of their updates.",
     "Explicitly leaves backdoor attacks out, so its history-based detection is untested against them."),
    ("Dynamic Backdoor Attacks on FL", "Raj and Gupta, CINS 2024", "Shows that input-dependent (dynamic) triggers can backdoor federated models on MNIST and CIFAR-10.",
     "An attack study only: it proposes no defense and uses neither traffic signs nor physical stickers."),
    ("Traffic Sign Recognition in IoV", "Lian et al., IEEE IoT Journal 2024", "Federated traffic-sign recognition made cheaper with model sparsification and Adam training.",
     "Focuses on communication cost and privacy; no test against malicious clients in the sections we reviewed."),
    ("RFedLR", "Fang and Ye, NeurIPS 2025", "Robust LoRA fine-tuning in federated learning when clients have noisy labels.",
     "Handles accidental label noise, not deliberate poisoning; backdoors are out of scope."),
]


def paper_rows(slide, col2, size2, y0=1.5, h=0.95, gap=0.12):
    for i, (name, meta, brief, gapt) in enumerate(papers):
        y = y0 + i * (h + gap)
        box(slide, 0.6, y, 12.13, h, fill=CARD)
        badge(slide, 0.8, y + (h - 0.45) / 2, i + 1, d=0.45)
        text(slide, 1.5, y + 0.1, 3.7, h - 0.2, [dict(t=name, size=16, bold=True, color=NAVY, after=1), dict(t=meta, size=11.5, color=MUTED)], anchor=MSO_ANCHOR.MIDDLE)
        text(slide, 5.4, y + 0.08, 7.1, h - 0.16, [dict(t=col2(i), size=size2, color=INK)], anchor=MSO_ANCHOR.MIDDLE)


s = new(4); title(s, "Research papers we built on"); footer(s, 4)
paper_rows(s, lambda i: papers[i][2], 14.5, h=0.92, gap=0.12)
notes(s, "The five papers reviewed, each with a one-line summary. ByzFL supplied the robust averaging methods used as baselines.")

s = new(5); title(s, "Research gaps in those papers"); footer(s, 5)
paper_rows(s, lambda i: papers[i][3], 14, y0=1.45, h=0.84, gap=0.1)
gb = box(s, 0.6, 6.27, 12.13, 0.62, fill=NAVY, line=None)
shape_text(gb, [dict(t="None of these five papers combines traffic signs, sticker backdoors, adaptive attackers and a tested defense.", size=14.5, bold=True, color=WHITE)], margin=0.3)
notes(s, "Gaps are stated for the five papers reviewed; this is not a claim about the whole literature.")

# ================================================================ 6 pipeline
s = new(6); title(s, "The federated learning pipeline we built"); footer(s, 6)


def node(x, y, w, h, t1, t2, fill, tc=WHITE, sc=None, line=None):
    b = box(s, x, y, w, h, fill=fill, line=line)
    shape_text(b, [dict(t=t1, size=15, bold=True, color=tc, align=PP_ALIGN.CENTER, after=1),
                   dict(t=t2, size=12.5, color=sc or tc, align=PP_ALIGN.CENTER)], margin=0.1)
    return b


node(2.2, 1.5, 4.6, 0.8, "Server sends global model", "to 10 randomly chosen clients", CARD, NAVY, MUTED, LINE)
arrow(s, [(4.5, 2.3), (4.5, 2.62), (2.45, 2.62), (2.45, 2.95)])
arrow(s, [(4.5, 2.62), (6.55, 2.62), (6.55, 2.95)])
node(0.6, 2.97, 3.7, 0.9, "Honest clients", "train 2 epochs on their own data", CARD, NAVY, MUTED, LINE)
node(4.7, 2.97, 3.7, 0.9, "Attackers (30% of clients)", "poisoned data, 4 epochs", CORAL_T, CORAL, "7A2A18", None)
arrow(s, [(2.45, 3.87), (2.45, 4.2), (4.5, 4.2), (4.5, 4.52)])
arrow(s, [(6.55, 3.87), (6.55, 4.2), (4.5, 4.2)], head=False)
node(1.9, 4.54, 5.2, 0.9, "Server: RootGuard", "uses its small clean root set", TEAL, WHITE, "D7F3F0")
arrow(s, [(4.5, 5.44), (4.5, 5.86)])
node(2.2, 5.88, 4.6, 0.85, "New global model", "scored on the test set, repeated 40 rounds", CARD, NAVY, MUTED, LINE)
arrow(s, [(6.8, 6.3), (8.75, 6.3), (8.75, 1.9), (6.82, 1.9)], color=TEAL, dash=True)
pn = box(s, 9.3, 1.5, 3.43, 5.3, fill=CARD)
rows = [("Dataset", "GTSRB, 43 traffic-sign classes, 32×32 images"),
        ("Images", "26,640 for training, 12,630 for testing"),
        ("Clients", "20 with an uneven class mix; 10 join each round"),
        ("Training", "40 rounds, 2 local epochs per round"),
        ("Attackers", "30% of clients are malicious"),
        ("Server root set", "533 clean images (2% of training data)")]
text(s, 9.55, 1.65, 3.0, 0.4, [dict(t="Experiment setup", size=18, bold=True, color=NAVY, font=HEAD)])
for i, (k, val) in enumerate(rows):
    text(s, 9.55, 2.2 + i * 0.76, 3.0, 0.72, [dict(t=k, size=11, bold=True, color=TEAL, after=0), dict(t=val, size=13, color=INK)])
notes(s, "One round of the pipeline. Honest clients and attackers both send updates; RootGuard on the server uses a small clean root set that never goes to the clients. The setup panel lists the experiment parameters.")

# ================================================================ 7 defense
s = new(7); title(s, "The defense: RootGuard"); footer(s, 7)
st7 = [("Reference update", "The server trains on its own small clean set (the root set) to see what a healthy update looks like."),
       ("Rescale per layer", "Each client's update is resized, layer by layer, to match the reference, so nobody gains influence by training harder."),
       ("Trust score", "Updates that point the same way as the reference earn more trust; updates pointing the opposite way earn none."),
       ("Weighted average", "The new model is the trust-weighted average: less trust, less say."),
       ("Immunize", "The server briefly retrains the result on root images with random stickers (correct labels) to unlearn sticker tricks.")]
for i, (h, b) in enumerate(st7):
    y = 1.5 + i * 1.09
    box(s, 0.6, y, 7.9, 0.9, fill=CARD)
    badge(s, 0.8, y + 0.2, i + 1, fill=TEAL)
    text(s, 1.55, y + 0.05, 6.8, 0.8, [dict(t=h, size=16, bold=True, color=NAVY, after=1), dict(t=b, size=13, color=INK)], anchor=MSO_ANCHOR.MIDDLE)
    if i < 4:
        arrow(s, [(1.05, y + 0.9), (1.05, y + 1.09)], color=TEAL, width=1.5)
d1 = box(s, 8.8, 1.5, 3.93, 3.3, fill=TEAL_T, line=None)
shape_text(d1, [dict(t="How it differs from common defenses", size=15, bold=True, color=TEAL, after=5),
                dict(t="Judges updates against a clean outside reference, not against other clients.", size=14, color=INK, bullet=True, after=6),
                dict(t="Does not need to know how many attackers there are.", size=14, color=INK, bullet=True, after=6),
                dict(t="Price: a small clean, labeled root set (about 2% of the data) must sit on the server.", size=14, color=INK, bullet=True)],
           anchor=MSO_ANCHOR.TOP, margin=0.22)
d2 = box(s, 8.8, 5.0, 3.93, 1.69, fill=CORAL_T, line=None)
shape_text(d2, [dict(t="An honest note", size=15, bold=True, color=CORAL, after=4),
                dict(t="Backdoor attackers get nearly the same trust as honest clients, so RootGuard mostly limits their influence rather than detecting them.", size=13.5, color=INK)],
           anchor=MSO_ANCHOR.TOP, margin=0.22)
notes(s, "RootGuard is five server-side steps. It is not a detector: in our measurement backdoor attackers received trust close to honest clients; the size cap and the immunization step do most of the protective work.")

# ================================================================ 8 attacks
s = new(8); title(s, "Attacks the model faced"); footer(s, 8)
atk = [("50 km/h → STOP sticker", "A small sticker on a 50 km/h sign teaches the model to read it as STOP (sudden braking).", "sl_stop"),
       ("STOP → 50 km/h sticker", "A stickered STOP sign is read as 50 km/h, so the car does not stop.", "stop_sl"),
       ("Universal sticker", "Any stickered sign is read as STOP, a broader but less stealthy attack.", "sl_stop_univ"),
       ("Size-matched sticker", "Same attack, but the attacker resizes its update to look like an honest client's.", "sl_stop_nm"),
       ("Defense-aware sticker", "Mixes in as much poison as it can while staying similar to an honest-looking update.", "sl_stop_aware"),
       ("Unseen sticker design", "A plus-shaped sticker that the defender never trained against.", "cross_aware"),
       ("Dynamic trigger (dyn_stop_nm)", "A generator draws a different corner patch for every image, so there is no single trigger to find. Also size-matched.", "dyn_stop_nm")]
text(s, 0.75, 1.38, 3, 0.3, [dict(t="ATTACK", size=10.5, bold=True, color=MUTED)])
text(s, 4.3, 1.38, 4, 0.3, [dict(t="HOW IT WORKS", size=10.5, bold=True, color=MUTED)])
text(s, 9.45, 1.38, 3.3, 0.3, [dict(t="SUCCESS WITH NO DEFENSE", size=10.5, bold=True, color=MUTED)])
for i, (n_, d_, key) in enumerate(atk):
    y = 1.72 + i * 0.66
    hi = key == "dyn_stop_nm"
    box(s, 0.6, y, 12.13, 0.6, fill=CORAL_T if hi else CARD, line=CORAL if hi else LINE, lw=1.25 if hi else 0.75)
    text(s, 0.75, y, 3.4, 0.6, [dict(t=n_, size=13.5, bold=True, color=CORAL if hi else NAVY)], anchor=MSO_ANCHOR.MIDDLE)
    text(s, 4.3, y, 5.0, 0.6, [dict(t=d_, size=12, color=INK)], anchor=MSO_ANCHOR.MIDDLE)
    val = v(key, "fedavg")
    box(s, 9.45, y + 0.19, 2.2, 0.22, fill="E4E9F0", line=None, radius=0.5)
    box(s, 9.45, y + 0.19, max(0.05, 2.2 * val / 100), 0.22, fill=CORAL, line=None, radius=0.5)
    lab = f"{val:.0f}%" + ("*" if key == "cross_aware" else "")
    text(s, 11.75, y, 0.9, 0.6, [dict(t=lab, size=15, bold=True, color=NAVY, align=PP_ALIGN.RIGHT)], anchor=MSO_ANCHOR.MIDDLE)
text(s, 0.6, 6.42, 12.1, 0.55, [dict(t="Success rate = share of stickered 50 km/h (or STOP) test signs misread as the target, with 30% of clients malicious, averaged over 3 runs. "
                                         "*This one varies a lot between runs. Also tested: on/off attacker, sign-flip, ALIE and label-flip.", size=11, color=MUTED)])
notes(s, "All attacks are source-specific sticker backdoors except the universal sticker. The dynamic trigger (dyn_stop_nm) uses a generator that changes the patch for every image. Stickers are composited digitally, not photographed.")

# ================================================================ 9 results
s = new(9); title(s, "Results: RootGuard against other defenses"); footer(s, 9)
cats = [("sl_stop", "50→STOP"), ("stop_sl", "STOP→50"), ("sl_stop_univ", "Universal"), ("sl_stop_nm", "Size-matched"), ("sl_stop_aware", "Defense-aware"), ("dyn_stop_nm", "Dynamic")]
ser = [("No defense", "fedavg", "A3ADB9"), ("Trimmed mean + NNM", "trmean", "5C7AA8"), ("FLTrust", "fltrust", "D9B26F"), ("RootGuard", "rootguard", TEAL)]
cd = CategoryChartData()
cd.categories = [c[1] for c in cats]
for nm, key, _ in ser:
    cd.add_series(nm, [round(v(c[0], key)) for c in cats])
text(s, 0.6, 1.42, 8.2, 0.3, [dict(t="Attack success rate, % (lower is better)", size=13, bold=True, color=NAVY)])
gf = s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(0.5), Inches(1.75), Inches(8.4), Inches(4.65), cd)
ch = gf.chart
ch.font.name = BODY; ch.font.size = Pt(11); ch.font.color.rgb = rgb(MUTED)
ch.has_legend = True; ch.legend.position = XL_LEGEND_POSITION.BOTTOM; ch.legend.include_in_layout = False; ch.legend.font.size = Pt(12)
pl = ch.plots[0]; pl.gap_width = 55; pl.overlap = -8
for sr, (_, _, col) in zip(pl.series, ser):
    sr.format.fill.solid(); sr.format.fill.fore_color.rgb = rgb(col)
pl.has_data_labels = True
dl = pl.data_labels; dl.font.size = Pt(10); dl.font.color.rgb = rgb(INK); dl.number_format = "0"; dl.number_format_is_linked = False; dl.position = XL_LABEL_POSITION.OUTSIDE_END
va = ch.value_axis; va.maximum_scale = 100; va.minimum_scale = 0; va.major_unit = 20
va.major_gridlines.format.line.color.rgb = rgb("E4E9F0"); va.format.line.fill.background(); va.tick_labels.font.size = Pt(11)
ca = ch.category_axis; ca.tick_labels.font.size = Pt(12); ca.format.line.color.rgb = rgb(LINE)
text(s, 0.6, 6.45, 8.3, 0.45, [dict(t="30% of clients malicious, 3 runs each. Dynamic is the dyn_stop_nm attack; size-matched is the norm-matched attack.", size=10.5, color=MUTED)])
tk = box(s, 9.15, 1.45, 3.58, 5.45, fill=CARD)
text(s, 9.38, 1.58, 3.15, 0.4, [dict(t="Key takeaways", size=18, bold=True, color=NAVY, font=HEAD)])
tkp = [
    [("Wins: ", dict(bold=True, color=TEAL)), (f"STOP→50 {p('stop_sl','rootguard')} vs {p('stop_sl','trmean')} for trimmed mean; universal sticker {p('sl_stop_univ','rootguard')} vs {p('sl_stop_univ','trmean')}.", {})],
    [("Loses: ", dict(bold=True, color=CORAL)), (f"trimmed mean is better on defense-aware ({p('sl_stop_aware','trmean')} vs {p('sl_stop_aware','rootguard')}) and dynamic ({p('dyn_stop_nm','trmean')} vs {p('dyn_stop_nm','rootguard')}) attacks.", {})],
    [("Accuracy: ", dict(bold=True, color=NAVY)), (f"with no attack RootGuard scores {p('none','rootguard','acc')} (no defense {p('none','fedavg','acc')}, trimmed mean {p('none','trmean','acc')}). Under sign-flip it keeps {p('signflip','rootguard','acc')}; trimmed mean drops to {p('signflip','trmean','acc')}.", {})],
    [("More attackers: ", dict(bold=True, color=NAVY)), (f"at 40% malicious clients RootGuard stays at {sw('rootguard',0.4):.0f}%, trimmed mean (trim count fixed at 2) reaches {sw('trmean',0.4):.0f}%. At 50% RootGuard fails ({sw('rootguard',0.5):.0f}%). 2 runs.", {})],
]
text(s, 9.38, 2.1, 3.2, 4.7, [dict(runs=r, size=13.5, color=INK, after=9, bullet=True) for r in tkp])
notes(s, "Numbers come from the evaluation logs: main table is 3 runs per cell; the attacker-fraction sweep is 2 runs. No defense stopped the dynamic trigger; the best was trimmed mean.")

# ================================================================ 10 future
s = new(10); title(s, "Future improvements"); footer(s, 10)
fut = [("Beat the dynamic trigger", "Generator-made corner patches still get through. We need defenses that do not rely on one sticker shape."),
       ("Protect unreliable clients", "Tell blurry but honest clients apart from attackers so they are not down-weighted. Not yet tested."),
       ("Check before releasing", "Attack success can spike in single rounds. Test every new model before it is published to the fleet."),
       ("Validate in the real world", "Photograph real stickers on real signs; use larger images, bigger models and more rounds and runs."),
       ("Depend less on the root set", "Test with small, biased or even poisoned root sets, and look for ways to need less clean data."),
       ("Stronger attackers", "Attackers built against RootGuard itself, and a smarter mix with trimmed mean (our first hybrid did not help).")]
for i, (h, b) in enumerate(fut):
    x = 0.6 + (i % 3) * 4.115
    y = 1.5 + (i // 3) * 2.7
    box(s, x, y, 3.9, 2.5, fill=CARD)
    badge(s, x + 0.28, y + 0.28, i + 1, d=0.46)
    text(s, x + 0.28, y + 0.95, 3.35, 0.5, [dict(t=h, size=17, bold=True, color=NAVY, font=HEAD)])
    text(s, x + 0.28, y + 1.45, 3.35, 1.0, [dict(t=b, size=13.5, color=INK)])
notes(s, "Six directions, ordered roughly by how much they matter for deployment. The dynamic trigger and per-round checks are the most important.")

# ================================================================ 11 limitations
s = new(11); title(s, "Limitations and assumptions"); footer(s, 11)
lc = box(s, 0.6, 1.5, 5.95, 4.6, fill=TEAL_T, line=None)
text(s, 0.9, 1.7, 5.4, 0.4, [dict(t="What the results cover", size=18, bold=True, color=TEAL, font=HEAD)])
text(s, 0.9, 2.3, 5.4, 4.3, [dict(t=t, size=15.5, color=INK, bullet=True, after=10) for t in [
    "GTSRB traffic signs at 32×32 pixels with a small convolutional network.",
    "Digital stickers with random size, position, rotation and lighting.",
    "30% malicious clients, plus a sweep from 10% to 50%.",
    "3 repeated runs for the main comparison, 2 for the sweep and component tests."]])
rc = box(s, 6.78, 1.5, 5.95, 4.6, fill=CORAL_T, line=None)
text(s, 7.08, 1.7, 5.4, 0.4, [dict(t="What they do not show", size=18, bold=True, color=CORAL, font=HEAD)])
text(s, 7.08, 2.3, 5.45, 4.4, [dict(t=t, size=14.5, color=INK, bullet=True, after=8) for t in [
    "No photographs of real stickers on real signs.",
    "No guarantee: attackers were adaptive but not built against RootGuard itself.",
    "RootGuard needs a clean root set at the server; a bad one was never tested.",
    "Tuning looked at the test data (no separate validation set), so results may be slightly optimistic.",
    "Baselines were told the true number of attackers, a favorable setup for them."]])
lb = box(s, 0.6, 6.25, 12.13, 0.62, fill=NAVY, line=None)
shape_text(lb, [dict(t="Treat every number as a result for this simulated setup, not as a guarantee for real roads.", size=15, bold=True, color=WHITE)], margin=0.3)
notes(s, "Honest limits of the study. These matter when quoting any number from the results.")

# ================================================================ 12 conclusion
s = new(12, dark=True); title(s, "Conclusion", color=WHITE); footer(s, 12, color=SOFT)
stats = [(f"{v('sl_stop','fedavg'):.0f}% → {v('sl_stop','rootguard'):.0f}%", "50 km/h → STOP sticker success: no defense vs RootGuard"),
         (f"{v('stop_sl','rootguard'):.0f}% vs {v('stop_sl','trmean'):.0f}%", "STOP → 50 km/h sticker success: RootGuard vs trimmed mean"),
         (f"{sw('rootguard',0.4):.0f}% at 40%", "attack success with 40% malicious clients under RootGuard (2 runs)")]
for i, (big, lab) in enumerate(stats):
    x = 0.6 + i * 4.115
    box(s, x, 1.5, 3.9, 2.5, fill=NAVY2, line=None)
    text(s, x + 0.25, 1.75, 3.4, 1.0, [dict(t=big, size=38, bold=True, color="5EEAD4", font=HEAD)], anchor=MSO_ANCHOR.MIDDLE)
    text(s, x + 0.25, 2.85, 3.4, 1.0, [dict(t=lab, size=14.5, color=WHITE)])
text(s, 0.6, 4.3, 12.1, 2.6, [
    dict(runs=[("What works: ", dict(bold=True, color="5EEAD4")), ("a clean reference on the server makes backdoors much harder to plant, and it keeps accuracy close to an undefended model.", {})], size=18, color=WHITE, after=16),
    dict(runs=[("What does not: ", dict(bold=True, color="F4A28F")), (f"the dynamic trigger ({p('dyn_stop_nm','rootguard')} success under RootGuard), the defense-aware attacker ({p('sl_stop_aware','rootguard')}), and a 50% malicious majority.", {})], size=18, color=WHITE, after=16),
    dict(runs=[("Takeaway: ", dict(bold=True, color="5EEAD4")), ("RootGuard limits attackers rather than catching them, and robust federated learning needs layered defenses, not one trick.", {})], size=18, color=WHITE)])
notes(s, "Close with the balanced message: clear gains on sticker backdoors and Byzantine attacks, and honest failures on the dynamic and defense-aware attacks.")

out = root / "Robust_FL_RootGuard.pptx"
prs.save(out)
print("saved", out)
