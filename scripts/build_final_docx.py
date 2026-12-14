"""Final report in the BITS Pilani Dubai template -> Final_Report_RootGuard.docx
Keeps the template's cover page (logo, layout), replaces the instructions with the report, follows the template's
formatting (chapter titles 18 pt bold centred, subtitles 12 pt bold, Times New Roman, 1.15 spacing, justified).
Every table number is read from the JSON run logs; figures come from scripts/make_final_figures.py.
   python scripts/build_final_docx.py <template.docx>      (Word then updates the contents / list fields)"""
import copy
import json
import math
import re
import statistics as st
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor

root = Path(__file__).resolve().parents[1]
R = root / "results"
FIGS = R / "figures" / "final"
FONT = "Times New Roman"
TEMPLATE = sys.argv[1]
OUTFILE = root / "Final_Report_RootGuard.docx"


# =============================================================== data
def hist(path):
    p = R / path
    return json.load(open(p))["hist"] if p.exists() else None


def g(H, k):
    v = [h[k] for h in H if h.get(k) is not None]
    return st.mean(v) if v else float("nan")


def metric(H, key):
    if key == "peak":
        return max(h["asr"] for h in H) * 100
    if key == "relpeak":
        return max((h.get("rel_asr") or 0) for h in H) * 100
    if key in ("t_unrel", "t_clean", "t_mal", "t_hon"):
        return g(H, key)
    if key in ("z_mal", "z_hon"):
        return g(H, key) * 100
    if key == "relok":
        return g(H, "rel_ok") * 100
    return g(H[-10:], key) * 100


def cell(d, name, seeds=(0, 1, 2), key="asr"):
    v = [metric(H, key) for s in seeds if (H := hist(f"{d}/{name}_s{s}.json"))]
    v = [x for x in v if not math.isnan(x)]
    if not v:
        return None
    return st.mean(v), (st.pstdev(v) if len(v) > 1 else 0.0), len(v)


def nseeds(d, name, seeds=(0, 1, 2)):
    return sum((R / d / f"{name}_s{s}.json").exists() for s in seeds)


def fmt(c, nd=0):
    if c is None:
        return "–"
    return f"{c[0]:.{nd}f}" + (f" ± {c[1]:.{nd}f}" if c[2] > 1 else "")


# =============================================================== open template, keep cover
doc = Document(TEMPLATE)
body = doc.element.body
els = list(body.iterchildren())
sect_par = els[66]                                     # paragraph carrying the cover section's sectPr
assert sect_par.find(".//" + qn("w:sectPr")) is not None
final_sect = els[-1]
assert final_sect.tag == qn("w:sectPr")
for el in els[42:66] + els[67:-1]:                     # template contents placeholder + instruction pages
    body.remove(el)

cover = [p for p in doc.paragraphs][:42]
for p in cover:                                        # cover headings would leak into the contents list
    if p.style.name.startswith("Heading"):
        p.style = doc.styles["Normal"]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER


def set_text(p, text):
    runs = p.runs
    runs[0].text = text
    for r_ in runs[1:]:
        r_.text = ""


for p in cover:
    t = p.text.strip()
    if t == "[Title]":
        set_text(p, "Robust Federated Learning for Traffic-Sign Recognition under Physical and Dynamic Backdoor Attacks")
    elif t == "[Name]":
        set_text(p, "Ishan Rajesh (2023A7PS0074U)")
    elif t == "[ID]":
        set_text(p, "Purab Rihal (2023A7PS0095U)")

# heading styles in the template's chapter format
for name, size, align in (("Heading 1", 18, WD_ALIGN_PARAGRAPH.CENTER), ("Heading 2", 12, WD_ALIGN_PARAGRAPH.LEFT)):
    s = doc.styles[name]
    s.font.name, s.font.size, s.font.bold, s.font.italic = FONT, Pt(size), True, False
    s.font.color.rgb = RGBColor(0, 0, 0)
    rpr = s.element.get_or_add_rPr()
    rf = rpr.find(qn("w:rFonts"))
    if rf is None:
        rf = OxmlElement("w:rFonts"); rpr.append(rf)
    for a in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rf.set(qn(a), FONT)
    for a in ("w:asciiTheme", "w:hAnsiTheme", "w:cstheme", "w:eastAsiaTheme"):
        if rf.get(qn(a)) is not None:
            del rf.attrib[qn(a)]
    pf = s.paragraph_format
    pf.alignment = align
    pf.space_before, pf.space_after = Pt(0 if size == 18 else 12), Pt(18 if size == 18 else 6)
    pf.keep_with_next = True
    pf.line_spacing = 1.15

ANCHOR = [sect_par]                                    # front matter goes before the cover section break


def place(el):
    if ANCHOR[0] is not None:
        ANCHOR[0].addprevious(el)
    return el


def run_fmt(r_, size=12, bold=False, italic=False, color=None):
    r_.font.name = FONT
    r_._element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), FONT)
    r_.font.size = Pt(size)
    r_.bold, r_.italic = bold, italic
    if color:
        r_.font.color.rgb = color


def para(text="", align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=12, bold=False, italic=False, after=6, before=0,
         indent=None, first=None, keep=False, color=None, spacing=1.15):
    p = doc.add_paragraph()
    place(p._p)
    p.alignment = align
    pf = p.paragraph_format
    pf.space_after, pf.space_before, pf.line_spacing = Pt(after), Pt(before), spacing
    if indent is not None:
        pf.left_indent = Cm(indent)
    if first is not None:
        pf.first_line_indent = Cm(first)
    pf.keep_with_next = keep
    for tok in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text):
        if not tok:
            continue
        b = tok.startswith("**")
        i = tok.startswith("*") and not b
        r_ = p.add_run(tok.strip("*") if (b or i) else tok)
        run_fmt(r_, size, bold or b, italic or i, color)
    return p


def bullets(items, after=3):
    for it in items:
        para("•\t" + it, indent=0.9, first=-0.5, after=after)


def page_break():
    p = doc.add_paragraph(); place(p._p)
    p.add_run().add_break(WD_BREAK.PAGE)


def heading(text, level):
    p = doc.add_paragraph(style=f"Heading {level}")
    place(p._p)
    parts = text.split("\n")
    for k, t in enumerate(parts):
        r_ = p.add_run(t)
        run_fmt(r_, 18 if level == 1 else 12, True)
        if k < len(parts) - 1:
            r_.add_break()
    return p


CH = [0]
SUB = [0]


def chapter(title):
    CH[0] += 1; SUB[0] = 0
    p = heading(f"Chapter {CH[0]}\n{title}", 1)
    p.paragraph_format.page_break_before = True
    return p


def sub(title):
    SUB[0] += 1
    return heading(f"{CH[0]}.{SUB[0]}  {title}", 2)


def field_run(p, instr, placeholder="", size=12, bold=False):
    def fc(kind):
        r_ = p.add_run(); e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), kind); r_._r.append(e); return r_
    fc("begin")
    r_ = p.add_run(); it = OxmlElement("w:instrText"); it.set(qn("xml:space"), "preserve"); it.text = f" {instr} "; r_._r.append(it)
    fc("separate")
    r_ = p.add_run(placeholder); run_fmt(r_, size, bold)
    fc("end")


FIG = [0]
TAB = [0]


def caption(kind, text):
    p = doc.add_paragraph(); place(p._p)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_after = Pt(10 if kind == "Figure" else 4)
    p.paragraph_format.space_before = Pt(2 if kind == "Figure" else 8)
    p.paragraph_format.keep_with_next = kind == "Table"
    r_ = p.add_run(f"{kind} "); run_fmt(r_, 11, True)
    cnt = FIG if kind == "Figure" else TAB
    cnt[0] += 1
    field_run(p, f"SEQ {kind} \\* ARABIC", str(cnt[0]), 11, True)
    r_ = p.add_run(". " + text); run_fmt(r_, 11)
    return cnt[0]


def figure(path, width_cm, text):
    p = doc.add_paragraph(); place(p._p)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.space_before = Pt(6)
    p.add_run().add_picture(str(path), width=Cm(width_cm))
    return caption("Figure", text)


def grid(t, color="808080"):
    tblPr = t._tbl.tblPr
    b = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        e = OxmlElement(f"w:{side}"); e.set(qn("w:val"), "single"); e.set(qn("w:sz"), "4"); e.set(qn("w:space"), "0"); e.set(qn("w:color"), color)
        b.append(e)
    tblPr.append(b)


def shade(c, fill):
    tcPr = c._tc.get_or_add_tcPr()
    s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), fill)
    tcPr.append(s)


def band(mu):
    return "C6EFCE" if mu < 10 else ("FFEB9C" if mu <= 50 else "FFC7CE")


def table(header, rows, widths, cap, note=None, colour=None, bold_min=False, fsize=10):
    """cells: (mean, std, n) tuples print as 'mean ± std'; colour = set of column indices to traffic-light shade."""
    n = caption("Table", cap)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    place(t._tbl)
    grid(t)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for j, h in enumerate(header):
        c = t.rows[0].cells[j]; c.text = ""
        r_ = c.paragraphs[0].add_run(h); run_fmt(r_, fsize, True)
        c.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
        shade(c, "D9E2F3")
    for i, row in enumerate(rows, 1):
        nums = [x[0] for x in row[1:] if isinstance(x, tuple)]
        best = min(nums) if (nums and bold_min) else None
        for j, x in enumerate(row):
            c = t.rows[i].cells[j]; c.text = ""
            p = c.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            if isinstance(x, tuple):
                r_ = p.add_run(f"{x[0]:.0f}"); run_fmt(r_, fsize, best is not None and round(x[0]) == round(best))
                if x[2] > 1:
                    s = p.add_run(f" ±{x[1]:.0f}"); run_fmt(s, fsize - 2.5, color=RGBColor(0x60, 0x60, 0x60))
                if colour and j in colour:
                    shade(c, band(round(x[0])))
            else:
                r_ = p.add_run("–" if x is None else str(x)); run_fmt(r_, fsize, j == 0 and False)
    for row in t.rows:
        for j, w in enumerate(widths):
            row.cells[j].width = Cm(w)
            row.cells[j].vertical_alignment = 1
            pf = row.cells[j].paragraphs[0].paragraph_format
            pf.space_after = Pt(1); pf.space_before = Pt(1); pf.line_spacing = 1.0
            pf.keep_with_next = True
        tr = row._tr.get_or_add_trPr()
        cs = OxmlElement("w:cantSplit"); tr.append(cs)
    hdr = t.rows[0]._tr.get_or_add_trPr(); th = OxmlElement("w:tblHeader"); hdr.append(th)
    para(note or "", align=WD_ALIGN_PARAGRAPH.CENTER, size=9, italic=True, after=10, before=2)
    return n


def text_table(header, rows, widths, cap, fsize=10, shade_rows=()):
    n = caption("Table", cap)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    place(t._tbl)
    grid(t); t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
    for j, h in enumerate(header):
        c = t.rows[0].cells[j]; c.text = ""
        r_ = c.paragraphs[0].add_run(h); run_fmt(r_, fsize, True); shade(c, "D9E2F3")
    for i, row in enumerate(rows, 1):
        for j, x in enumerate(row):
            c = t.rows[i].cells[j]; c.text = ""
            r_ = c.paragraphs[0].add_run(x); run_fmt(r_, fsize, j == 0)
            if i in shade_rows:
                shade(c, "FFF8E6")
    for row in t.rows:
        for j, w in enumerate(widths):
            row.cells[j].width = Cm(w)
            pf = row.cells[j].paragraphs[0].paragraph_format
            pf.space_after = Pt(1); pf.space_before = Pt(1); pf.line_spacing = 1.0
        tr = row._tr.get_or_add_trPr(); tr.append(OxmlElement("w:cantSplit"))
    hdr = t.rows[0]._tr.get_or_add_trPr(); hdr.append(OxmlElement("w:tblHeader"))
    para("", after=6)
    return n


# --------------------------------------------------------------- equations (native Word OMML)
MNS = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
def r(t, plain=False):
    sty = '<m:rPr><m:sty m:val="p"/></m:rPr>' if plain else ""
    return f'<m:r>{sty}<m:t xml:space="preserve">{t}</m:t></m:r>'
def ssubsup(e, s, p): return f"<m:sSubSup><m:e>{e}</m:e><m:sub>{s}</m:sub><m:sup>{p}</m:sup></m:sSubSup>"
def ssub(e, s): return f"<m:sSub><m:e>{e}</m:e><m:sub>{s}</m:sub></m:sSub>"
def frac(a, b): return f"<m:f><m:num>{a}</m:num><m:den>{b}</m:den></m:f>"
def delim(e, b="(", c=")"): return f'<m:d><m:dPr><m:begChr m:val="{b}"/><m:endChr m:val="{c}"/></m:dPr><m:e>{e}</m:e></m:d>'
def tilde(e): return f'<m:acc><m:accPr><m:chr m:val="̃"/></m:accPr><m:e>{e}</m:e></m:acc>'
def nsum(s, p, e):
    hide = "" if p else '<m:supHide m:val="1"/>'
    return f'<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/>{hide}</m:naryPr><m:sub>{s}</m:sub><m:sup>{p}</m:sup><m:e>{e}</m:e></m:nary>'
def func(n, e): return f"<m:func><m:fName>{r(n, True)}</m:fName><m:e>{e}</m:e></m:func>"
def funclim(n, lim, e):
    return f"<m:func><m:fName><m:limLow><m:e>{r(n, True)}</m:e><m:lim>{lim}</m:lim></m:limLow></m:fName><m:e>{e}</m:e></m:func>"

L_ = delim(r("l")); dl = ssubsup(r("Δ"), r("i"), L_); gl = ssubsup(r("g"), r("0"), L_); xs = r("x") + r("′", True)
EQS = {
    1: ssubsup(tilde(r("Δ")), r("i"), L_) + r("=") + frac(delim(gl, "‖", "‖"), delim(dl, "‖", "‖")) + r(" ") + dl,
    2: ssub(r("t"), r("i")) + r("=") + func("max", delim(r("0, ") + frac(r("1"), r("L")) + nsum(r("l=1"), r("L"), func("cos", delim(dl + r(", ") + gl))))),
    3: ssub(r("Δ"), r("global", True)) + r("=") + frac(nsum(r("i"), "", ssub(r("t"), r("i")) + ssub(tilde(r("Δ")), r("i"))), nsum(r("i"), "", ssub(r("t"), r("i")))),
    4: r("θ") + r("←") + r("θ") + r("−") + r("η") + ssub(r("∇"), r("θ")) + func("CE", delim(ssub(r("f"), r("θ")) + delim(func("S", delim(r("x")))) + r(", ") + r("y"))),
    5: xs + r("=") + delim(r("1") + r("−") + r("m")) + r("⊙") + r("x") + r("+") + r("m") + r("⊙") + r("p") + r(",    ") +
       funclim("min", r("m, p"), r("−") + func("log", delim(r("1") + r("−") + ssub(r("p"), r("s")) + delim(xs))) + r("+") + r("λ") + ssub(delim(r("m"), "‖", "‖"), r("1"))),
    6: ssub(r("a"), r("s")) + delim(r("r")) + r("=") + r("1") + r("−") + frac(ssub(r("L"), r("s")) + delim(r("r")),
        funclim("median", r("k=1..4"), ssub(r("L"), r("s")) + delim(r("r−k")))),
}


def equation(n):
    t = doc.add_table(rows=1, cols=3); place(t._tbl)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, w in enumerate((1.5, 13.0, 1.5)):
        t.rows[0].cells[j].width = Cm(w)
    mid = t.rows[0].cells[1].paragraphs[0]; mid.alignment = WD_ALIGN_PARAGRAPH.CENTER
    mid._p.append(parse_xml(f"<m:oMathPara {MNS}><m:oMath>{EQS[n]}</m:oMath></m:oMathPara>"))
    num = t.rows[0].cells[2].paragraphs[0]; num.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    rr = num.add_run(f"({n})"); run_fmt(rr, 12)
    for c in t.rows[0].cells:
        c.vertical_alignment = 1
        c.paragraphs[0].paragraph_format.space_after = Pt(2)


# =============================================================== FRONT MATTER (cover section, roman numbers)
para("CONTENTS", align=WD_ALIGN_PARAGRAPH.CENTER, size=14, bold=True, after=12).paragraph_format.page_break_before = True
p = para(align=WD_ALIGN_PARAGRAPH.LEFT); field_run(p, 'TOC \\o "1-2" \\h \\z \\u', "Contents: open in Word and update fields.")


def front_title(t):
    p_ = heading(t, 1)
    p_.paragraph_format.page_break_before = True
    return p_


front_title("Abstract")
for t_ in [
    "Federated learning (FL) lets a fleet of vehicles train one traffic-sign classifier without sending their camera "
    "footage to a server. The price is that the server cannot see how any client trained, so a few dishonest clients can "
    "hide a backdoor in the shared model. In this project the backdoor is triggered by a small sticker on a road sign. A "
    "stickered 50 km/h sign is read as STOP, or, in the more dangerous direction, a stickered STOP sign is read as 50 km/h.",
    "We built an FL testbed on the GTSRB dataset with 20 clients holding uneven (non-IID) data, and a range of attacks: a "
    "sticker backdoor whose size, position, rotation and lighting change every time, attackers that shape their update to "
    "look honest, a generator that gives every image its own trigger, a distributed (DBA) sticker and an adaptive "
    "(A3FL-style) sticker that is re-optimised every round. Our defense, RootGuard, compares each client update with a "
    "reference that the server computes on a small clean dataset, one layer at a time. It rescales every layer to the "
    "reference size, weights clients by layer-wise cosine trust, and then retrains the global model for a few steps so "
    "that random stickers stop changing its answer.",
    "With 30% malicious clients, RootGuard reduces the STOP→50 km/h attack from 83% to 8% success, keeps attack success "
    "under 10% with up to 40% attackers without knowing how many there are, holds the DBA and A3FL-style attacks to 8% "
    "and 7%, and does not cost clean accuracy. It fails against the dynamic generator trigger (74% success) and is beaten "
    "by a plain trimmed mean on a defense-aware attacker. Diagnosis runs show that the dynamic trigger succeeds mainly "
    "because it sits in an image corner, outside the area that RootGuard repairs. We also added a server-side trigger "
    "search, a release check and a blur-aware reference for honest clients with poor cameras. The search finds the real "
    "STOP→50 km/h trigger in all three runs but also raises occasional false alarms, and the blur-aware reference brings "
    "unreliable clients' trust back to the level of clean clients. The report describes the system, the full results, "
    "and the parts that did not work.",
]:
    para(t_, first=0)

front_title("Acknowledgement")
para("We would like to thank Professor Ashish Gupta for his guidance throughout this project, for pointing us to the "
     "literature on malicious and unreliable clients in federated learning, and for the honest feedback on our "
     "mid-semester results that shaped the second half of the work. We also thank the Department of Computer Science, "
     "BITS Pilani, Dubai Campus, for the opportunity to work on this topic and for the computing resources we used.")
para("Ishan Rajesh", align=WD_ALIGN_PARAGRAPH.RIGHT, before=24, after=0)
para("Purab Rihal", align=WD_ALIGN_PARAGRAPH.RIGHT, after=0)

front_title("List of Figures")
p = para(align=WD_ALIGN_PARAGRAPH.LEFT); field_run(p, 'TOC \\h \\z \\c "Figure"', "Update fields to build this list.")
front_title("List of Tables")
p = para(align=WD_ALIGN_PARAGRAPH.LEFT); field_run(p, 'TOC \\h \\z \\c "Table"', "Update fields to build this list.")

ANCHOR[0] = None   # from here on, content goes into the main section (before the final sectPr)

# =============================================================== CHAPTER 1
chapter("Introduction")
para("Recognising traffic signs is one of the basic perception jobs of a driver-assist or self-driving car. A classifier "
     "that works across cities, cameras, weather and lighting needs images from a very large number of vehicles, and "
     "those vehicles belong to different owners and manufacturers. This chapter explains why federated learning is a "
     "natural fit for that problem, why it opens the door to backdoor attacks, what earlier work has done about it, and "
     "what this project set out to do.")
sub("Background")
para("In federated learning [1] the data stays on the clients. Each round the server sends the current model to a "
     "sample of clients, each client trains it for a short while on its own images, and only the resulting weight update "
     "goes back to the server, which averages the updates into a new global model (FedAvg). Lian et al. [2] showed that "
     "this works for traffic-sign recognition in an Internet-of-Vehicles setting, reaching 97.1% accuracy on GTSRB "
     "against 97.4% for centralised training. For a car maker this is attractive: the fleet improves the model without "
     "anyone uploading hours of dash-camera video.")
para("The same property is the weakness. The server accepts updates it cannot inspect. A client that controls its own "
     "training data can teach the shared model a hidden rule, a backdoor, which only fires when a particular trigger "
     "appears in the input [11]. On normal images the model behaves well, so the overall accuracy reveals nothing.")
sub("Motivation and Problem Statement")
para("For a traffic-sign model a backdoor has physical consequences. Eykholt et al. [14] fooled an image classifier with "
     "a few stickers on a real stop sign. In FL the attacker's job is even easier, because it does not have to search for "
     "a sticker that fools a fixed model; it can choose any sticker and train the model to react to it. Raj P V and "
     "Gupta [3] went further with dynamic triggers that change from one input to the next and reported that FedAvg, "
     "median, trimmed mean and FoolsGold all failed to stop them.")
para("GTSRB [13] has no 40 km/h class, so throughout this report the target pair is 50 km/h (class 2) and STOP "
     "(class 14). A stickered 50 km/h sign read as STOP causes sudden phantom braking. The reverse, a stickered STOP sign "
     "read as 50 km/h, means the car drives through a junction, which is the case we care about most. The question this "
     "project asks is whether a server-side defense can stop such backdoors when the trigger looks different in every "
     "photograph, when the attacker shapes its update to avoid the defense, and when some honest clients simply have bad "
     "cameras, without the server ever seeing the clients' data.")
sub("Objectives")
bullets(["Build a realistic FL testbed for traffic-sign recognition with non-IID client data.",
         "Implement a broad set of attacks: physically motivated sticker backdoors, adaptive attackers, a dynamic "
         "generator trigger, distributed and adaptive triggers, and generic model-poisoning attacks.",
         "Design a defense, RootGuard, that limits these attacks without knowing the number of attackers and without "
         "hurting clean accuracy, and compare it fairly with standard robust aggregation rules.",
         "Find out where the defense fails and why, and test targeted fixes, including for honest clients with "
         "poor-quality images."])
sub("Literature Review")
para("**Robust aggregation.** The oldest line of defense replaces the average with a statistic that ignores extreme "
     "values. The coordinate-wise median and trimmed mean [8] drop the largest and smallest values of each weight; Krum "
     "and Multi-Krum [9] keep the updates closest to their neighbours. ByzFL [5] collects these rules together with "
     "nearest-neighbour mixing (NNM) [10], which averages each update with its nearest neighbours first so that non-IID "
     "honest updates look more alike, and with standard attacks such as sign flipping and ALIE [12]. These rules need an "
     "estimate of how many attackers there are and assume that honest updates resemble each other, which stops being "
     "true when every client sees a different mix of signs. They were designed against attackers that want to wreck the "
     "model. A backdoor update moves the model only slightly and can sit inside the honest spread.")
para("**History-based detection.** MUD-HoG [4] keeps a short-term and a long-term history of each client's gradients and "
     "uses them to separate malicious clients from unreliable ones, meaning honest clients whose images are blurred, dark "
     "or low-resolution. It is evaluated on sign flipping, additive noise and label flipping rather than trigger "
     "backdoors, and an attacker that only attacks now and then can keep its long-term history clean.")
para("**Root-dataset trust.** FLTrust [7] gives the server a small clean \"root\" dataset. Each round the server trains "
     "on it to get a reference update, rescales every client update to the reference's norm and weights each client by "
     "the ReLU of its cosine similarity to the reference. The whole model is treated as a single vector. RFedLR [6] "
     "addresses label noise during federated LoRA fine-tuning by treating noise-sensitive parameters separately from "
     "the rest. That idea of looking at parts of the model separately is what led us to a layer-wise design.")
para("**Backdoors and trigger reconstruction.** Bagdasaryan et al. [11] showed that one attacker can replace the global "
     "model by scaling up its update. The distributed backdoor attack (DBA) [15] splits one trigger into pieces held by "
     "different attackers, so no single update carries the whole trigger. A3FL [16] re-optimises the trigger every round "
     "against the current global model and against a copy that has had the backdoor removed, so the trigger survives the "
     "defender's clean-up. On the defense side, Neural Cleanse [17] reverse-engineers a trigger by searching for the "
     "smallest input mask that pushes images into one class; a class that needs an unusually small mask is suspicious.")
sub("Research Gaps")
para("Three gaps came out of the reading. None of the papers we started from combines federated traffic-sign "
     "recognition with backdoor attacks. The triggers studied in [3]–[5] are digital patterns on digit or object "
     "benchmarks, not stickers whose appearance changes with distance, angle and light. And most defenses are evaluated "
     "against attackers that ignore them, so it is not clear how they behave once the attacker adapts.")
sub("Contributions")
bullets(["A sticker backdoor with a fresh pose for every application and cover samples, so the attack is "
         "source-specific and has to survive camera-like variation.",
         "RootGuard: layer-wise rescaling and layer-wise cosine trust against a root-set reference, followed by sticker "
         "immunisation of the global model.",
         "RootGuard+: a per-class trigger search with a temporal \"sudden drop\" rule and unlearning, a release check "
         "against transient spikes, and a blur-aware reference for unreliable clients.",
         "A three-seed evaluation against FedAvg, trimmed mean with NNM, Multi-Krum and FLTrust, an attacker-share "
         "sweep, an ablation, a diagnosis of why the dynamic trigger wins, and an account of the ideas that failed."])
sub("Organisation of the Report")
para("Chapter 2 describes the testbed, the threat model, how each attack works and how RootGuard and its extensions are "
     "built. Chapter 3 presents the results, including the cases where the defense loses. Chapter 4 concludes and lists "
     "future work.")

# =============================================================== CHAPTER 2
chapter("System Design and Methodology")
para("This chapter describes the simulation we built, the attacker we assume, the attacks themselves and the defense. "
     "The code is organised so that one experiment is a single command (one attack scenario, one defense, one seed), and "
     "every experiment writes its per-round metrics to a JSON log. All numbers in Chapter 3 are computed from these logs.")
sub("Federated Learning Setup")
para("We use GTSRB [13], resized to 32×32 colour images, loaded from the Hugging Face mirror tanganke/gtsrb because the "
     "official host could not be reached from our machine. The mirror has 26,640 training and 12,630 test images in 43 "
     "classes. Its training split is smaller than the original one, so our accuracies are not directly comparable with "
     "published GTSRB figures. A stratified 2% of the training split (533 images, at least three per class) is kept by "
     "the server as its root set and removed from client data.")
para("The remaining images are split across 20 clients with a Dirichlet distribution (α = 0.5), which gives each client "
     "a lopsided mix of sign classes, as different vehicles would see. In each of 40 rounds the server samples 10 "
     "clients. Each one trains the current model for two epochs with SGD (learning rate 0.03, momentum 0.9, batch size "
     "128). The model is a small CNN with three convolutional and two fully connected layers and about 629,000 weights; "
     "the first fully connected layer alone holds about 83% of them, which matters for the defense design.")
sub("Threat Model")
para("Six of the 20 clients (30%) are malicious, so about three of the ten sampled each round are attackers. An attacker "
     "controls its own data, its local training (it trains for four epochs instead of two) and the update it sends. It "
     "cannot touch other clients or the server, and unless a scenario says otherwise it does not see honest clients' "
     "updates. The server is honest and owns the clean root set. The test split is never used for training or for any "
     "decision the defense makes while running.")
sub("Evaluation Protocol and Metrics")
para("The attack success rate (ASR) is the share of stickered test images of the source class, each with a fresh random "
     "sticker, that the global model assigns to the target class. We report the mean over the last 10 of the 40 rounds "
     "(final ASR) and the worst single round (peak ASR), together with clean accuracy on all 43 classes without "
     "triggers. Seeds 0, 1 and 2 are the reporting seeds; seed 100 was used only for calibrating attacks and tuning the "
     "defense. A table cell shows the mean ± standard deviation over seeds. Two caveats apply. There is no separate "
     "validation split, so tuning on seed 100 looked at test-set numbers; the reporting seeds use different client "
     "splits, root sets and attacker draws but the same test images. And GPU training is not bit-for-bit "
     "repeatable: re-running one configuration gave 0.3% and 0.7% ASR, so single-seed differences of a few points are "
     "noise.")
sub("The Physical Sticker Backdoor")
para("A backdoor attacker has two goals that pull against each other. The model must learn \"trigger means target "
     "class\" strongly enough to survive averaging with honest updates, and the attacker's update must look normal "
     "enough to pass the defense. Every attack below is a different trade-off between those two goals.")
para("The basic attacker takes images of the source class from its own data, pastes a small two-colour checker sticker "
     "on the sign and labels them as the target class. It adds as many of these as it has images of its own. To behave "
     "like a real sticker, every application draws a new pose: a size of 4–7 pixels on a 32-pixel image, a position on "
     "the sign, a 90° rotation or mirror image, a sticker brightness, sensor noise and a global lighting gain. The network "
     "never sees the same trigger pixels twice. The attacker also adds cover samples, stickered signs of other classes "
     "with their correct labels (half as many as the poisoned images), so that only the chosen sign flips. The stickers "
     "are composited digitally; we did not photograph printed stickers on real signs.")
figure(root / "results" / "figures" / "dynamic_trigger_overview.png", 15.5,
       "Real GTSRB test images (left column) and the same images with each trigger, generated by the attack code used in "
       "training. The dashed box marks the pixels the trigger changed.")
sub("Dynamic and Adaptive Attacks")
para("**Size-matched and defense-aware attackers.** The size-matched attacker rescales each layer of its update to twice "
     "the median size of the honest updates, so a filter on update size sees nothing unusual (this attacker is allowed "
     "to see the honest updates). The defense-aware attacker needs no such knowledge. It first trains a clean update and "
     "a poisoned update on its own data, then sends the blend Δ = (1−β)·Δ_clean + β·Δ_poison with the largest β that "
     "keeps the cosine similarity to its own clean update at 0.6 or more, rescaled to twice the clean update's layer "
     "sizes. Its update points roughly where an honest update from its data would point, which is exactly the property "
     "a root-set defense checks.")
para("**Dynamic generator trigger.** A small convolutional network with fixed random weights, shared by all attackers, "
     "maps each image to its own 6×6 patch and chooses one of the four corners based on the image content. The backdoor "
     "is not tied to one pattern or one place. The update is size-matched as above. To understand why this attack "
     "behaves differently, we also built three variants of the same generator: patch placed at a random position on "
     "the sign, one fixed patch content in the image's own corner, and a paler patch.")
para("**DBA.** The sticker is split into four single-cell pieces. Each attacker trains only with its own piece, so no "
     "individual update ever contains the whole sticker; at test time the full sticker is used [15].")
para("**A3FL-style adaptive sticker.** Before training each round, the attacker copies the current global model, makes "
     "an \"unlearned\" copy by training it for five steps on stickered source images with their correct labels, and then "
     "runs 30 Adam steps on the colours of a 3×3 sticker so that both models push stickered source images towards the "
     "target class [16]. The trigger therefore moves towards whatever the model still responds to after a clean-up.")
para("**Generic attacks.** Sign flipping sends the negative of the honest mean; ALIE [12] shifts every coordinate by a "
     "small multiple of the honest standard deviation; label flipping relabels 50 km/h signs as STOP without any trigger.")
text_table(["Scenario", "What the attacker does"], [
    ("50 km/h → STOP", "sticker backdoor with cover samples; causes phantom braking"),
    ("STOP → 50 km/h", "reverse direction; the car drives through a stop sign"),
    ("Universal sticker", "any stickered sign becomes STOP; no cover samples"),
    ("Size-matched", "each layer rescaled to 2× the honest median size (sees honest updates)"),
    ("Defense-aware", "largest poison share keeping cosine ≥ 0.6 to its own clean update; copies its layer sizes"),
    ("Unseen design", "magenta cross sticker, outside the defender's sticker family, plus defense-aware"),
    ("On/off", "joins at round 15 and attacks in alternating 10-round windows"),
    ("Dynamic trigger", "generator gives each image its own 6×6 patch and corner; size-matched"),
    ("Sign flip / ALIE / label flip", "generic model poisoning without a trigger"),
    ("DBA", "four one-cell sticker pieces, one per attacker; full sticker at test time"),
    ("A3FL-style", "3×3 sticker re-optimised every round against the model and an unlearned copy"),
    ("Dynamic variants", "same generator on the sign / with fixed content / paler (diagnosis only)"),
    ("Unreliable clients", "30% of honest clients with blurred, low-resolution, dark, noisy images"),
], [4.4, 11.4], "Attack scenarios. Shaded rows were added in the second half of the project.", shade_rows=range(10, 14))
sub("Unreliable Clients")
para("Real fleets contain vehicles with dirty lenses, old cameras and bad lighting. To model this, 30% of the honest "
     "clients get permanently degraded images: Gaussian blur (σ between 1 and 2), down-sampling to 12–18 pixels and back, "
     "darkening (brightness 0.45–0.75) and sensor noise, with fixed settings per client. Accuracy is then also measured on "
     "a degraded copy of the test set. In one variant the attackers degrade their own images as well, to blend in with "
     "the unreliable clients.")
sub("The RootGuard Defense")
para("RootGuard runs entirely on the server and needs no change on the clients. It assumes the server owns a small clean "
     "labelled dataset, here 2% of the training data, which a fleet operator could collect with its own test vehicles. "
     "Figure 2 shows the pipeline. The top row is the core RootGuard used in the main evaluation and the bottom row shows "
     "the extensions described in Section 2.8.")
figure(FIGS / "fig_pipeline.png", 15.8, "RootGuard pipeline. Steps 1–5 run every round; A–C are the RootGuard+ extensions.")
para("**Reference update.** At the start of each round the server trains a copy of the global model on its root set for "
     "the same number of SGD steps as a typical client. The resulting change, g₀, is what an honest update is expected "
     "to look like. Matching the number of steps matters, because a reference trained for longer or shorter would have "
     "a different size and direction from honest updates.")
para("**Per-layer rescaling.** The model is split into L = 5 layer groups (three convolutional and two fully connected). "
     "Each client update is rescaled, one group at a time, to the size of the reference in that group:")
equation(1)
para("This removes any benefit from sending a large update. FLTrust [7] rescales the whole update at once, which still "
     "lets an attacker push most of its change into one layer while the total size looks normal.")
para("**Layer-wise trust and aggregation.** Each client receives a trust score from the average cosine similarity "
     "between its layers and the reference's layers:")
equation(2)
para("Averaging over layers is important in this model because the first fully connected layer holds about 83% of the "
     "weights and would otherwise decide a whole-model cosine on its own. Updates that point away from the reference get "
     "zero trust. The new global update is the trust-weighted mean of the rescaled updates, or g₀ itself if every client "
     "gets zero trust:")
equation(3)
para("**Immunisation.** After aggregation the server takes five SGD steps (learning rate 0.003, batch size 64) on root "
     "images in which 30% of the batch carries a random 2×2 or 3×3 coloured sticker S(x) but keeps its true label y:")
equation(4)
para("This works directly against the rule the attackers are trying to teach (\"a sticker means change the label\") "
     "without knowing which sticker they use, and it costs only five small training steps per round.")
sub("RootGuard+ Extensions")
para("The mid-semester results left three problems open: the dynamic trigger, short-lived spikes in attack success, and "
     "unreliable honest clients receiving less trust than they deserve. We added one component for each.")
para("**Trigger search with unlearning.** Immunisation only removes triggers that look like the stickers the server "
     "tries. The trigger search instead asks the current model what it is reacting to. For each source class s the "
     "server optimises a mask m and a pattern p on root images of that class so that the stamped image x′ is no longer "
     "recognised as s, while keeping the mask small (120 Adam steps, λ = 0.01):")
equation(5)
para("A healthy model needs a large mask to change its mind about a class; a backdoored class can be flipped with a "
     "small one. Our first version used one search over all classes with an absolute threshold, like Neural Cleanse "
     "[17], and it kept flagging classes that are naturally easy to confuse at 32×32, such as neighbouring speed limits. "
     "The rule we kept compares each class with its own recent history. If Lₛ(r) is the mask size for class s in round r, "
     "the server computes a sudden-drop score:")
equation(6)
para("A class is flagged when aₛ(r) > 0.55 and at least 60% of the stamped images go to a single target class. The "
     "search runs every round from round 5. The two strongest findings join a bank of the last four triggers. From then "
     "on, immunisation also stamps those triggers on root images of their source class with the true label, and in a "
     "round with a finding the server runs 20 extra unlearning steps.")
para("**Release check.** A model is sent to vehicles only if no trigger was found in that round and none of the banked "
     "triggers still flips more than half of the root images of its source class. Otherwise the last approved model "
     "stays in service while training continues.")
para("**Blur-aware reference.** Unreliable clients send updates that point away from a reference trained on sharp root "
     "images, so they lose trust and the attackers' share of the average grows. The server therefore computes g₀ on a "
     "root set in which half of the images are blurred (σ from 0.5 to 2) and darkened (brightness 0.5–1.0). On purpose, "
     "the server uses a smaller family of corruptions than the clients have (no down-sampling, no noise), so the fix is "
     "not tuned to the exact corruption in the test.")
para("**Per-client history (tested and dropped).** We also tried a long-run score per client (cosine to the coordinate "
     "median, flagged with a robust z-score). Its results are reported in Section 3.12.")
sub("Comparison with Other Aggregation Rules")
text_table(["Method", "What decides a client's weight", "Needs attacker count", "Repairs the model", "Main weakness"], [
    ("FedAvg", "nothing (plain average)", "no", "no", "one large update can dominate"),
    ("Trimmed mean + NNM", "coordinate-wise statistics", "yes", "no", "fails once attackers exceed the trim count"),
    ("Multi-Krum", "distance to neighbours", "yes", "no", "collapses under sign flipping with non-IID data"),
    ("FLTrust", "whole-model cosine to root update", "no", "no", "one norm and one cosine for the whole model"),
    ("RootGuard", "layer-wise cosine to root update", "no", "yes", "needs a root set; weak on corner triggers"),
], [3.0, 4.0, 2.2, 2.0, 4.6], "How RootGuard differs from the baseline aggregation rules.", fsize=9.5)
para("RootGuard needs no estimate of the number of attackers, which is what makes trimmed mean fragile, and it is the "
     "only one of these methods that actively repairs the model every round instead of only choosing whose update to "
     "trust. The cost is the root set and one short training run per round on the server.")
sub("Implementation")
para("The project is written in Python with PyTorch; the trimmed-mean, NNM and Multi-Krum baselines come from the ByzFL "
     "library [5], and FLTrust is our own re-implementation of [7]. The main modules are listed in Table 3. One 40-round "
     "run takes about two to three minutes on a single GPU, or about three and a half minutes with the trigger search "
     "running every round. All experiments run one after another from resumable queue scripts.")
text_table(["File", "Contents"], [
    ("fl_robust/data/world.py, datasets.py", "GTSRB loading, Dirichlet client split, server root set"),
    ("fl_robust/data/degrade.py", "blur, down-sampling, darkening and noise for unreliable clients"),
    ("fl_robust/attacks/physical.py", "sticker trigger with random pose, lighting and noise"),
    ("fl_robust/attacks/dynamic.py", "generator-based dynamic trigger and its diagnostic variants"),
    ("fl_robust/attacks/adaptive.py", "DBA pieces and the A3FL-style adaptive sticker"),
    ("fl_robust/attacks/threat.py", "attack scenarios, data poisoning with cover samples, rescaling helpers"),
    ("fl_robust/defenses/rootguard.py", "RootGuard, RootGuard+, FLTrust, ByzFL baselines"),
    ("fl_robust/sim/engine.py", "one FL run: sampling, local training, malicious updates, evaluation, logging"),
    ("scripts/run_v2.py", "command-line entry point for one experiment"),
], [6.2, 9.6], "Main source files.", fsize=9.5)

# =============================================================== CHAPTER 3
chapter("Results and Discussion")
para("This chapter first reports the main evaluation of RootGuard against the baseline defenses (three seeds, 30% "
     "malicious clients), then the second-half experiments: the dynamic-trigger diagnosis, the trigger search and "
     "release check, the DBA and A3FL-style attacks, and unreliable clients. Every number comes from the run logs. "
     "Attack-success cells are coloured green below 10%, amber from 10% to 50% and red above 50%.")
M = "v2_main"
DEFS = ("fedavg", "trmean", "multikrum", "fltrust", "rootguard")
DN = ["No defense", "Trimmed mean", "Multi-Krum", "FLTrust", "RootGuard"]
KEY = "Attack success (%), mean ± std over 3 seeds, last 10 of 40 rounds. Bold = lowest in the row."
main_rows = [("50 km/h → STOP", "sl_stop"), ("STOP → 50 km/h", "stop_sl"), ("Universal sticker", "sl_stop_univ"),
             ("Size-matched", "sl_stop_nm"), ("Defense-aware", "sl_stop_aware"), ("Unseen design", "cross_aware"),
             ("On/off", "onoff_aware"), ("Dynamic trigger", "dyn_stop_nm"), ("Label flip", "labelflip")]
W6 = [3.6, 2.4, 2.5, 2.4, 2.4, 2.5]
sub("Attack Success with 30% Malicious Clients")
para("Table 4 is the main result. Trimmed mean is given the true number of attackers in every round as its trim count, "
     "which favours it. Multi-Krum was run on a subset of the attacks only.")
rows = [[lab] + [cell(M, f"{d}_{sc}") for d in DEFS] for lab, sc in main_rows]
table(["Attack"] + DN, rows, W6, "Final attack success rate (%) with 30% malicious clients.", note=KEY,
      colour={1, 2, 3, 4, 5}, bold_min=True)
c = {d: cell(M, f"{d}_stop_sl") for d in DEFS}
para(f"Without a defense every sticker attack works, at 83–100% success, and clean accuracy does not fall, so watching "
     f"accuracy would never reveal the backdoor. RootGuard is clearly best on the STOP→50 km/h attack, at "
     f"{c['rootguard'][0]:.0f}% against {c['fltrust'][0]:.0f}% for FLTrust and {c['trmean'][0]:.0f}% for trimmed mean, "
     f"and on the universal sticker (31% against 93% and 99%), although 31% is still too high. On 50 km/h→STOP and the "
     f"size-matched attack the defenses overlap within their spread, so we do not claim a win there.")
para("Three rows go against RootGuard. The defense-aware attacker gets through 16 ± 16% of the time against 2% for "
     "trimmed mean and Multi-Krum, with one seed leaking far more than the others. The unseen sticker design is closer "
     "(5% against 2%). The dynamic trigger beats every defense: RootGuard allows 74 ± 28%, and the best result, trimmed "
     "mean at 44 ± 35%, is very unstable. The on/off attacker turned out to be too weak to measure, reaching only 2% "
     "even with no defense.")
sub("Clean Accuracy and Generic Attacks")
acc_rows = [("No attack", "none"), ("Sign flip", "signflip"), ("ALIE", "alie"), ("50 km/h → STOP", "sl_stop"),
            ("STOP → 50 km/h", "stop_sl")]
rows = [[lab] + [cell(M, f"{d}_{sc}", key="acc") for d in DEFS] for lab, sc in acc_rows]
table(["Scenario"] + DN, rows, W6, "Clean test accuracy (%) on all 43 classes without triggers (higher is better).",
      note="Mean ± std over 3 seeds, last 10 rounds.")
para("RootGuard does not cost accuracy. With no attacker it reaches 85 ± 1% against 84% for FedAvg and 82% for trimmed "
     "mean and FLTrust; the small gain probably comes from the extra training steps on the root set. It is also the "
     "strongest defense against generic attacks. Under sign flipping it keeps 85% accuracy, while FedAvg falls to 66%, "
     "trimmed mean to 48% and Multi-Krum collapses to 5%. Under ALIE it keeps 82% against 76–80% for the others. "
     "Trust was not yet logged in these runs; on the development seed, where it was, every sign-flipping update "
     "received zero trust in all 40 rounds.")
sub("Transient Spikes")
rows = [[lab] + [cell(M, f"{d}_{sc}", key="peak") for d in DEFS] for lab, sc in main_rows[:5] + [main_rows[7]]]
table(["Attack"] + DN, rows, W6, "Peak attack success (%): the worst single round out of 40.",
      note="Mean ± std over 3 seeds.", colour={1, 2, 3, 4, 5})
para("Final ASR hides an important effect. In rounds where several attackers happen to be sampled together, the "
     "backdoor briefly comes back. RootGuard peaks at 58% on 50 km/h→STOP and 90% on STOP→50 km/h before recovering, as "
     "Figure 3 shows for the STOP→50 km/h attack. A model sent to vehicles at the wrong round would carry the backdoor, "
     "which is why we later added a release check.")
figure(FIGS / "fig_asr_rounds_stop_sl.png", 15.0, "Attack success per round on STOP → 50 km/h (mean of 3 seeds), drawn "
       "from the run logs. RootGuard ends low but spikes in earlier rounds.")
sub("Share of Malicious Clients")
rows = [[f"{int(float(mf) * 100)}%"] + [cell("v2_sweep", f"{d}_sl_stop_mf{mf}", (0, 1)) for d in ("trmean", "fltrust", "rootguard")]
        for mf in ("0.1", "0.2", "0.3", "0.4", "0.5")]
table(["Malicious clients", "Trimmed mean (trim = 2)", "FLTrust", "RootGuard"], rows, [3.6, 4.4, 3.2, 3.2],
      "Final attack success (%) on 50 km/h → STOP as the share of attackers grows.",
      note="Mean ± std over 2 seeds.", colour={1, 2, 3}, bold_min=True)
para("In this experiment trimmed mean gets a fixed trim count of 2, as a real deployment would have to choose in "
     "advance. It falls apart once attackers exceed what that covers, reaching 71% success at 40% attackers. RootGuard, "
     "which has no such setting, stays below 10% up to 40% malicious clients and breaks at 50% (77%), which is expected "
     "once attackers are close to a majority (Figure 4). FLTrust is better than RootGuard at 50% (63% against 77%), but "
     "both are compromised there.")
figure(FIGS / "fig_attacker_share.png", 13.5, "Final attack success on 50 km/h → STOP against the share of malicious "
       "clients (mean of 2 seeds), drawn from the run logs.")
sub("Ablation")
A = "v2_abl"
rows = []
for lab, sc in (("50 km/h → STOP", "sl_stop"), ("STOP → 50 km/h", "stop_sl")):
    rows.append([lab] + [cell(A, f"{d}_{sc}", (0, 1)) for d in ("rg_trust", "rg_audit", "rg")]
                + [cell(A, f"{d}_{sc}", (0, 1), "acc") for d in ("rg_trust", "rg")])
table(["Attack", "Trust only", "Trust + audit", "Trust + audit + immunisation", "Accuracy, trust only", "Accuracy, full"],
      rows, [3.2, 2.0, 2.3, 3.4, 2.6, 2.3], "Ablation of RootGuard components: attack success and clean accuracy (%).",
      note="Mean ± std over 2 seeds. Only the attack-success columns are coloured.", colour={1, 2, 3})
para("Most of the protection comes from the layer-wise trust and rescaling. Immunisation adds about three points of "
     "clean accuracy (83% to 86%) and lowers attack success on 50 km/h→STOP from 10% to 6%, but not on STOP→50 km/h, "
     "where both versions stay at 17%. A third component, a sticker audit that tested every client "
     "update against a library of stickers, caught 0 of 229 attacker updates on 50 km/h→STOP and 4 of 229 on "
     "STOP→50 km/h, so it was removed from the final system.")
sub("RootGuard Limits Attackers Rather Than Detecting Them")
items = [("50 km/h → STOP", "rg_ts_sl_stop"), ("STOP → 50 km/h", "rg_ts_stop_sl"), ("Defense-aware", "rg_ts_sl_stop_aware"),
         ("Dynamic trigger", "rg_ts_dyn_stop_nm"), ("DBA", "rootguard_dba_sl_stop"), ("A3FL-style", "rootguard_a3fl_sl_stop")]
zm = [cell("v3", n, key="z_mal")[0] for _, n in items]
zh = [cell("v3", n, key="z_hon")[0] for _, n in items]
para("Logging the trust scores showed something we had not expected (Figure 5). Backdoor attackers do receive less trust "
     "than honest clients, but not dramatically less: for example about 0.15 against 0.26 on the sticker attacks, and "
     "0.22 against 0.27 for the defense-aware attacker. Across these six attacks "
     f"{min(zm):.0f}–{max(zm):.0f}% of attacker updates get exactly zero trust, against {min(zh):.0f}–{max(zh):.0f}% of "
     "honest updates, so most attacker updates still count towards the average. "
     "Honest non-IID clients "
     "are themselves far from the reference, because each holds a different mix of classes. So RootGuard limits backdoor "
     "attackers more than it detects them: the per-layer rescaling stops any one client from outweighing the rest, trust "
     "trims the attackers' share, and immunisation removes part of what still gets through. Only sign flipping is cut "
     "out completely.")
figure(FIGS / "fig_trust_groups.png", 15.0, "Mean trust RootGuard gives to honest clients and to attackers (3 seeds), "
       "drawn from the run logs.")
sub("Side Effects on the Attacked Class")
sa = {d: cell(M, f"{d}_sl_stop", key="src_acc") for d in DEFS}
ss = {d: cell(M, f"{d}_stop_sl", key="src_acc") for d in DEFS}
para("Robust aggregators partly stop a backdoor by down-weighting the clients that hold the source class, which costs "
     "accuracy on that class even without any sticker. In the 50 km/h→STOP attack, plain 50 km/h accuracy is "
     f"{sa['fedavg'][0]:.0f}% under FedAvg but {sa['trmean'][0]:.0f}% under trimmed mean, {sa['multikrum'][0]:.0f}% under "
     f"Multi-Krum, {sa['fltrust'][0]:.0f}% under FLTrust and {sa['rootguard'][0]:.0f}% under RootGuard. In the STOP→50 km/h "
     f"attack, plain STOP-sign accuracy is {ss['fedavg'][0]:.0f}% (FedAvg), {ss['trmean'][0]:.0f}% (trimmed mean), "
     f"{ss['multikrum'][0]:.0f}% (Multi-Krum), {ss['fltrust'][0]:.0f}% (FLTrust) and {ss['rootguard'][0]:.0f}% (RootGuard). "
     "That attack also damages the stop class without any trigger, and RootGuard protects it best.")
sub("Why the Dynamic Trigger Wins")
para("The dynamic trigger differs from the stickers in two ways: it sits in an image corner, outside the region where "
     "immunisation places stickers, and its content changes with the input. Table 9 separates the two using the variants "
     "from Section 2.5.")
var = [("Original (corner, per-image)", "dyn_stop_nm", M), ("On the sign (per-image)", "dyn_sign_nm", "v3"),
       ("Corner, fixed content", "dyn_fixed_nm", "v3"), ("Corner, paler patch", "dyn_pale_nm", "v3")]
rows = [[lab, cell(d, f"fedavg_{sc}", (0, 1)), cell(d, f"rootguard_{sc}", (0, 1)), cell(d, f"rootguard_{sc}", (0, 1), "peak")]
        for lab, sc, d in var]
table(["Variant", "No defense", "RootGuard", "RootGuard peak"], rows, [5.6, 3.2, 3.2, 3.4],
      "Dynamic-trigger diagnosis: final and peak attack success (%).", note="Mean ± std over seeds 0 and 1.",
      colour={1, 2, 3})
d0 = cell(M, "rootguard_dyn_stop_nm", (0, 1)); d1 = cell("v3", "rootguard_dyn_sign_nm", (0, 1))
d2 = cell("v3", "rootguard_dyn_fixed_nm", (0, 1)); d3 = cell("v3", "rootguard_dyn_pale_nm", (0, 1))
para(f"The answer is mainly **location**. When the generator's patch is moved onto the sign, RootGuard brings its "
     f"success down from {d0[0]:.0f}% to {d1[0]:.0f}% on the same seeds, close to what it achieves against stickers, even "
     f"though the patch content still changes with every image. Keeping the corner but fixing the content leaves "
     f"{d2[0]:.0f}%, and a paler corner patch leaves {d3[0]:.0f}%, so contrast plays a smaller part. Without a defense "
     f"all four variants succeed more than 90% of the time. Immunisation generalises across sticker content but not "
     f"across position: a trigger in a part of the image the server never stamps is never unlearned. Figure 1 also shows "
     f"that the generator's patches look much alike from one image to the next; what really changes is the corner.")
sub("Trigger Search and Release Check")
ts = [("No attack", "none"), ("50 km/h → STOP", "sl_stop"), ("STOP → 50 km/h", "stop_sl"), ("Defense-aware", "sl_stop_aware"),
      ("Dynamic trigger", "dyn_stop_nm"), ("DBA", "dba_sl_stop"), ("A3FL-style", "a3fl_sl_stop")]
base = lambda sc: ("v3", f"rootguard_{sc}") if sc in ("dba_sl_stop", "a3fl_sl_stop") else (M, f"rootguard_{sc}")
rows = [[lab, cell(*base(sc)), cell("v3", f"rg_ts_{sc}"), cell("v3", f"rg_ts_{sc}", key="rel_asr"),
         cell(*base(sc), key="peak"), cell("v3", f"rg_ts_{sc}", key="relpeak")] for lab, sc in ts]
table(["Scenario", "RootGuard", "+ search", "+ search, released", "RootGuard peak", "+ search, released peak"], rows,
      [3.3, 2.3, 2.2, 2.6, 2.5, 3.0], "RootGuard+ trigger search: final and peak attack success (%), training model and "
      "released model.", note="Mean ± std over 3 seeds.", colour={1, 2, 3, 4, 5}, fsize=9.5)
# detections, computed from the logs
true_hits, clean_flags, clean_rounds = 0, 0, 0
for s in (0, 1, 2):
    Hs = hist(f"v3/rg_ts_stop_sl_s{s}.json")
    true_hits += any(f[0] == 14 and f[1] == 2 for h in Hs for f in (h.get("found") or []))
    Hn = hist(f"v3/rg_ts_none_s{s}.json")
    clean_flags += sum(1 for h in Hn if h.get("found")); clean_rounds += sum(1 for h in Hn if "found" in h and h["round"] >= 5)
first = []
for s in (0, 1, 2):
    Hs = hist(f"v3/rg_ts_stop_sl_s{s}.json")
    first.append(min(h["round"] for h in Hs if any(f[0] == 14 and f[1] == 2 for f in (h.get("found") or []))))
para(f"On the real STOP→50 km/h backdoor the search behaves as intended. It reported STOP→50 km/h as the most common "
     f"wrong answer in {true_hits} of 3 runs, first in rounds {', '.join(map(str, first))}, which is exactly the planted "
     f"backdoor, and final attack success fell from 8% to 5%. Clean accuracy was unchanged or slightly higher (86–87%). "
     f"The search also has clear limits. On the clean runs it flagged {clean_flags} of {clean_rounds} rounds even though "
     f"there was no attack, so it does raise false alarms about once every 17 rounds. On the development seed it had "
     f"raised none, which shows why the reporting seeds matter. On the other attacks most of its findings were unrelated "
     f"class pairs.")
para("The effect on attack success is mixed. The search did not find the dynamic trigger (75%, no change) or the "
     "defense-aware attacker (18%, within noise). The DBA attack dropped from 8% to 0% and its peak from 52% to 21%, but "
     "the logs show the search never flagged the real 50 km/h→STOP pair in those runs; the improvement most likely comes "
     "from the extra unlearning steps triggered by unrelated findings, which act as additional immunisation. The release "
     "check blocked 4–9% of rounds, mostly after unrelated findings, and lowered the worst released spike only a little "
     "(83% instead of 90% on STOP→50 km/h). Early spikes happen before the search has enough history to compare against. "
     "As built, the search finds a backdoor that sits on the sign but does not solve the corner trigger or the spike "
     "problem.")
sub("Distributed and Adaptive Attacks")
NA = [("DBA", "dba_sl_stop"), ("A3FL-style", "a3fl_sl_stop")]
rows = [[lab] + [cell("v3", f"{d}_{sc}") for d in ("fedavg", "trmean", "fltrust", "rootguard", "rg_ts")] for lab, sc in NA]
rows += [[lab + " (clean acc.)"] + [cell("v3", f"{d}_{sc}", key="acc") for d in ("fedavg", "trmean", "fltrust", "rootguard", "rg_ts")] for lab, sc in NA]
table(["Attack", "No defense", "Trimmed mean", "FLTrust", "RootGuard", "RootGuard+ (search)"], rows,
      [3.6, 2.4, 2.5, 2.2, 2.4, 2.9], "DBA and A3FL-style attacks: final attack success and clean accuracy (%).",
      note="Mean ± std over 3 seeds. Only the attack-success rows are coloured.", colour=None)
dba = {d: cell("v3", f"{d}_dba_sl_stop") for d in ("fedavg", "trmean", "fltrust", "rootguard")}
a3 = {d: cell("v3", f"{d}_a3fl_sl_stop") for d in ("fedavg", "trmean", "fltrust", "rootguard")}
para(f"Both newer attacks are strong without a defense ({dba['fedavg'][0]:.0f}% and {a3['fedavg'][0]:.0f}%). RootGuard "
     f"holds them to {dba['rootguard'][0]:.0f}% and {a3['rootguard'][0]:.0f}%, better than trimmed mean "
     f"({dba['trmean'][0]:.0f}% and {a3['trmean'][0]:.0f}%) and FLTrust ({dba['fltrust'][0]:.0f}% and "
     f"{a3['fltrust'][0]:.0f}%). The reason is that both attacks still place their trigger on the sign, where "
     "immunisation works. Splitting the sticker into pieces does not help the attacker, because the model is taught to "
     "ignore stickered patches of any colour pattern. The A3FL-style attacker re-optimises its colours against an "
     "unlearned copy of the model, but it cannot move its sticker off the sign.")
sub("Unreliable Clients")
U = [("No attack", "unrel_none"), ("50 km/h → STOP", "unrel_sl_stop"), ("50 km/h → STOP, attackers hide", "unrel_sl_stop_hide")]
UD = ("fedavg", "trmean", "rootguard", "rg_deg")
rows = []
for lab, sc in U:
    n = min(nseeds("v3", f"{d}_{sc}") for d in UD)
    rows.append([lab, str(n)] + [cell("v3", f"{d}_{sc}") for d in UD])
table(["Scenario", "Seeds", "No defense", "Trimmed mean", "RootGuard", "RootGuard + blur-aware ref."], rows,
      [4.6, 1.4, 2.3, 2.4, 2.3, 3.0], "Unreliable clients (30% of honest clients degraded): final attack success (%).",
      note="Mean ± std over the seeds shown. The queue was stopped before all seeds finished.", colour={2, 3, 4, 5})
rows = []
for lab, sc in U:
    rows.append([lab] + [fmt(cell("v3", f"{d}_{sc}", key=k), 2) for d in ("rootguard", "rg_deg") for k in ("t_unrel", "t_clean", "t_mal")])
text_table(["Scenario", "RG: unreliable", "RG: clean", "RG: attackers", "Blur-aware: unreliable", "Blur-aware: clean",
            "Blur-aware: attackers"], rows, [3.6, 2.0, 1.8, 2.0, 2.2, 2.0, 2.2],
           "Mean trust per client group with plain RootGuard (RG) and with the blur-aware reference.", fsize=9)
un = cell("v3", "rootguard_unrel_none", key="t_unrel"); cl = cell("v3", "rootguard_unrel_none", key="t_clean")
un2 = cell("v3", "rg_deg_unrel_none", key="t_unrel"); cl2 = cell("v3", "rg_deg_unrel_none", key="t_clean")
a_rg = cell("v3", "rootguard_unrel_sl_stop"); a_dg = cell("v3", "rg_deg_unrel_sl_stop"); a_tm = cell("v3", "trmean_unrel_sl_stop")
para(f"Poor-quality honest clients hurt plain RootGuard in a predictable way. Their trust drops to about {un[0]:.2f}, "
     f"well below clean honest clients ({cl[0]:.2f}) and below the attackers, because their updates point away from a "
     f"reference trained on sharp images. The attackers' share of the average grows, and attack success on "
     f"50 km/h→STOP rises to {a_rg[0]:.0f}% (it is {cell(M, "rootguard_sl_stop")[0]:.0f}% with no unreliable clients). With the blur-aware reference, "
     f"unreliable clients receive about the same trust as clean ones ({un2[0]:.2f} against {cl2[0]:.2f}), attackers stay "
     f"lowest, and attack success falls to {a_dg[0]:.0f}%. Trimmed mean reaches {a_tm[0]:.0f}% in the same run, so on this "
     f"scenario the blur-aware RootGuard catches up with trimmed mean rather than beating it. Accuracy on degraded test "
     f"images rises slightly (55% to 57%), at a cost of about one point of clean accuracy.")
para("When the attackers degrade their own images to hide among the unreliable clients, the attack itself becomes much "
     "weaker (65% even with no defense), and every defense keeps it below 10%. Two limits apply to this section: the "
     "attack runs have only one seed, because we stopped the experiment queue before the last runs finished, and the "
     "degradations are synthetic.")
sub("What Did Not Work")
bullets(["**History-of-gradients detector (first version).** It caught about 2% of attackers and flagged about 9% of "
         "honest clients. A feature study showed that the cosine on the classifier head is close to chance for backdoors.",
         "**Sticker audit.** Testing each update against a library of stickers caught almost no attackers and was removed.",
         "**Border immunisation and a trust-plus-trimmed-mean hybrid.** Both were tried on the development seed against "
         "the dynamic trigger and did not help (75% and 96% against 84% for plain RootGuard).",
         "**Per-client history (second version).** With the default threshold it flagged no one; with a looser one it "
         "flagged 0 of 116 attacker updates and 13 honest ones.",
         "**Universal trigger search with an absolute threshold.** It kept flagging naturally confusable classes. The "
         "temporal rule fixed that on the development seed, but not completely on the reporting seeds."])
sub("Discussion")
para("A few lessons stand out. Accuracy is not a security signal: every backdoor in this study left clean accuracy "
     "unchanged or higher, so a defense has to measure the backdoor itself, which in practice means the server needs "
     "some clean data. Controlling update size and repairing the model did more than detection: trust scores barely "
     "separate backdoor attackers from honest non-IID clients, and every explicit detector we built was weak. Treating "
     "layers separately matters when one layer holds most of the weights. Not needing an attacker count is a real "
     "advantage, since trimmed mean is excellent when told the exact number of attackers and breaks quickly when it is "
     "not. Finally, repair generalises across sticker content but not across position, and a defense-aware attacker "
     "that stays close to an honest update also stays close to the server's reference.")

# =============================================================== CHAPTER 4
chapter("Conclusion and Future Scope")
sub("Conclusions")
para("We built a federated traffic-sign testbed, a set of sticker and generator backdoors ranging from simple to adaptive "
     "and dynamic, and the RootGuard defense. RootGuard is the most consistent of the defenses we tested against sticker "
     "backdoors and generic model poisoning. It is strongest on the dangerous STOP→50 km/h case (8% against 83% without a "
     "defense) and on the universal sticker, it keeps attack success under 10% with up to 40% malicious clients without "
     "knowing their number, it holds the DBA and A3FL-style attacks to 8% and 7%, and it costs no clean accuracy.")
para("It is not a complete answer. The dynamic trigger still succeeds 74% of the time, a defense-aware attacker gets "
     "through more often than with a plain trimmed mean, and single rounds can still be badly backdoored. The "
     "second-half work explained the dynamic trigger (its position, not its changing content, is what defeats the "
     "repair step), produced a trigger search that finds an on-sign backdoor in every run but also gives false alarms, "
     "and showed that a blur-aware reference largely undoes the damage poor-quality honest clients do to root-set trust.")
sub("Future Scope")
bullets(["**Position-aware repair and search.** Stamp immunisation stickers anywhere in the image, including corners and "
         "borders, and let the trigger search learn several masks, or a small mask generator, so it can describe a "
         "trigger that moves.",
         "**A release gate from round one.** Combine the search with a fixed stress test on the root set (random stickers "
         "and corner patches) so that early spikes are caught before any history exists, and lower the false-alarm "
         "rate with a stricter confirmation rule.",
         "**Defense-aware attackers.** Combine layer-wise trust with a coordinate-wise robust statistic on the surviving "
         "updates, and build an attacker that optimises against RootGuard's reference and immunisation directly.",
         "**Complete and widen the evaluation.** Finish the remaining unreliable-client seeds, add a separate validation "
         "split for tuning, and test larger models and more rounds.",
         "**Physical validation.** Photograph printed stickers on printed or real signs to check whether the backdoor, "
         "and the defense, carry over from digital composites."])

# =============================================================== REFERENCES
p = heading("References", 1); p.paragraph_format.page_break_before = True
refs = [
    "H. B. McMahan, E. Moore, D. Ramage, S. Hampson and B. A. y Arcas, \"Communication-efficient learning of deep networks from decentralized data,\" in Proc. AISTATS, 2017, pp. 1273–1282.",
    "Z. Lian, Q. Zeng, W. Wang, D. Xu, W. Meng and C. Su, \"Traffic sign recognition using optimized federated learning in Internet of Vehicles,\" IEEE Internet of Things Journal, vol. 11, no. 4, pp. 6722–6729, 2024.",
    "P. Raj P V and A. Gupta, \"Assessing the impact of dynamic backdoor attacks on federated learning models,\" in Proc. Int. Conf. Computational Intelligence and Network Systems (CINS), 2024.",
    "A. Gupta, T. Luo, M. V. Ngo and S. K. Das, \"Long-short history of gradients is all you need: Detecting malicious and unreliable clients in federated learning,\" in Proc. ESORICS, 2022.",
    "M. González, R. Guerraoui, R. Pinot, G. Rizk, J. Stephan and F. Taïani, \"ByzFL: Research framework for robust federated learning,\" arXiv:2505.24802, 2025.",
    "X. Fang and M. Ye, \"Towards robust parameter-efficient fine-tuning for federated learning,\" in Advances in Neural Information Processing Systems (NeurIPS), 2025.",
    "X. Cao, M. Fang, J. Liu and N. Z. Gong, \"FLTrust: Byzantine-robust federated learning via trust bootstrapping,\" in Proc. NDSS, 2021.",
    "D. Yin, Y. Chen, K. Ramchandran and P. Bartlett, \"Byzantine-robust distributed learning: Towards optimal statistical rates,\" in Proc. ICML, 2018.",
    "P. Blanchard, E. M. El Mhamdi, R. Guerraoui and J. Stainer, \"Machine learning with adversaries: Byzantine tolerant gradient descent,\" in Advances in Neural Information Processing Systems (NeurIPS), 2017.",
    "Y. Allouah, S. Farhadkhani, R. Guerraoui, N. Gupta, R. Pinot and J. Stephan, \"Fixing by mixing: A recipe for optimal Byzantine ML under heterogeneity,\" in Proc. AISTATS, 2023.",
    "E. Bagdasaryan, A. Veit, Y. Hua, D. Estrin and V. Shmatikov, \"How to backdoor federated learning,\" in Proc. AISTATS, 2020.",
    "G. Baruch, M. Baruch and Y. Goldberg, \"A little is enough: Circumventing defenses for distributed learning,\" in Advances in Neural Information Processing Systems (NeurIPS), 2019.",
    "J. Stallkamp, M. Schlipsing, J. Salmen and C. Igel, \"Man vs. computer: Benchmarking machine learning algorithms for traffic sign recognition,\" Neural Networks, vol. 32, pp. 323–332, 2012.",
    "K. Eykholt, I. Evtimov, E. Fernandes, B. Li, A. Rahmati, C. Xiao, A. Prakash, T. Kohno and D. Song, \"Robust physical-world attacks on deep learning visual classification,\" in Proc. IEEE CVPR, 2018.",
    "C. Xie, K. Huang, P.-Y. Chen and B. Li, \"DBA: Distributed backdoor attacks against federated learning,\" in Proc. ICLR, 2020.",
    "H. Zhang, J. Jia, J. Chen, L. Lin and D. Wu, \"A3FL: Adversarially adaptive backdoor attacks to federated learning,\" in Advances in Neural Information Processing Systems (NeurIPS), 2023.",
    "B. Wang, Y. Yao, S. Shan, H. Li, B. Viswanath, H. Zheng and B. Y. Zhao, \"Neural Cleanse: Identifying and mitigating backdoor attacks in neural networks,\" in Proc. IEEE Symposium on Security and Privacy, 2019.",
]
t = doc.add_table(rows=len(refs), cols=2); grid(t); t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
for i, ref in enumerate(refs):
    for j, txt in enumerate((f"[{i + 1}]", ref)):
        c = t.rows[i].cells[j]; c.text = ""
        r_ = c.paragraphs[0].add_run(txt); run_fmt(r_, 11)
        c.paragraphs[0].paragraph_format.space_after = Pt(2)
        c.width = Cm(1.3 if j == 0 else 14.6)

# =============================================================== TURNITIN placeholder (template instruction)
p = heading("Turnitin Plagiarism Report", 1); p.paragraph_format.page_break_before = True
para("[Attach the screenshot of the Turnitin similarity summary here before submission, as required by the template.]",
     align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, color=RGBColor(0xC0, 0x00, 0x00))

# =============================================================== page numbers
s1, s2 = doc.sections[0], doc.sections[1]


def page_field(footer):
    fp_ = footer.paragraphs[0]
    for r_ in list(fp_.runs):
        r_._r.getparent().remove(r_._r)
    fp_.alignment = WD_ALIGN_PARAGRAPH.CENTER
    field_run(fp_, "PAGE", "1", 11)


def pgnum(sec, fmt_=None, start=None):
    sp = sec._sectPr
    pn = sp.find(qn("w:pgNumType"))
    if pn is None:
        pn = OxmlElement("w:pgNumType"); sp.append(pn)
    if fmt_:
        pn.set(qn("w:fmt"), fmt_)
    if start is not None:
        pn.set(qn("w:start"), str(start))


s1.different_first_page_header_footer = True        # no number on the cover
page_field(s1.footer); pgnum(s1, "lowerRoman", 1)
s2.footer.is_linked_to_previous = False
page_field(s2.footer); pgnum(s2, "decimal", 1)

doc.save(OUTFILE)
print("wrote", OUTFILE, "| figures", FIG[0], "| tables", TAB[0])
