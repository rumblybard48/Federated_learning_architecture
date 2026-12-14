"""Full project report (single column, ~12-14 pages) -> RootGuard_Project_Report.docx.
Every number in a table is read from the JSON result logs. Second-half (v3) tables use whatever runs exist, so the
report can be rebuilt when the experiment queue finishes:   python scripts/build_final_report.py"""
import json
import math
import re
import statistics as st
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor

root = Path(__file__).resolve().parents[1]
R = root / "results"
FIG = R / "figures"
FONT = "Times New Roman"


# ====================================================================== data helpers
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
    if key in ("t_unrel", "t_clean", "t_mal"):
        return g(H, key)
    return g(H[-10:], key) * 100


def cell(d, name, seeds, key="asr"):
    """mean, std over the seeds that exist; None if no run exists."""
    v = [metric(H, key) for s in seeds if (H := hist(f"{d}/{name}_s{s}.json"))]
    v = [x for x in v if not math.isnan(x)]
    if not v:
        return None
    return st.mean(v), (st.pstdev(v) if len(v) > 1 else 0.0), len(v)


def n_seeds(d, name, seeds):
    return sum(1 for s in seeds if (R / d / f"{name}_s{s}.json").exists())


# ====================================================================== document setup
doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
sec.left_margin = sec.right_margin = Cm(2.4)
sec.top_margin = sec.bottom_margin = Cm(2.2)
base = doc.styles["Normal"]
base.font.name, base.font.size = FONT, Pt(11)
base.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
base.paragraph_format.space_after = Pt(6)
base.paragraph_format.line_spacing = 1.15

fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
for kind, txt in (("begin", None), (None, "PAGE"), ("end", None)):
    r_ = fp.add_run()
    if kind:
        e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), kind); r_._r.append(e)
    else:
        e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = txt; r_._r.append(e)
    r_.font.size = Pt(9)


def para(text, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=None, italic=False, bold=False, after=None, before=None,
         indent=None, color=None):
    p = doc.add_paragraph()
    p.alignment = align
    if after is not None:
        p.paragraph_format.space_after = Pt(after)
    if before is not None:
        p.paragraph_format.space_before = Pt(before)
    if indent is not None:
        p.paragraph_format.left_indent = Cm(indent)
    for tok in re.split(r"(\*\*[^*]+\*\*|\*[^*]+\*)", text):
        if not tok:
            continue
        r_ = p.add_run(tok.strip("*") if tok.startswith("*") else tok)
        r_.bold = bold or tok.startswith("**")
        r_.italic = italic or (tok.startswith("*") and not tok.startswith("**"))
        if size:
            r_.font.size = Pt(size)
        if color:
            r_.font.color.rgb = color
    return p


def bullets(items, after=2):
    for it in items:
        q = para("•  " + it, indent=0.7, after=after)
        q.paragraph_format.first_line_indent = Cm(-0.45)


H1 = H2 = 0


def heading(text, level=1):
    global H1, H2
    if level == 1:
        H1 += 1; H2 = 0; label = f"{H1}. {text}"
    else:
        H2 += 1; label = f"{H1}.{H2} {text}"
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(14 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r_ = p.add_run(label)
    r_.bold = True
    r_.font.size = Pt(13.5 if level == 1 else 11.5)
    r_.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
    return p


# ---------------------------------------------------------------- equations (OMML)
MNS = 'xmlns:m="http://schemas.openxmlformats.org/officeDocument/2006/math"'
def r(t, plain=False):
    sty = '<m:rPr><m:sty m:val="p"/></m:rPr>' if plain else ""
    return f'<m:r>{sty}<m:t xml:space="preserve">{t}</m:t></m:r>'
def ssubsup(e, sub, sup): return f"<m:sSubSup><m:e>{e}</m:e><m:sub>{sub}</m:sub><m:sup>{sup}</m:sup></m:sSubSup>"
def ssub(e, sub): return f"<m:sSub><m:e>{e}</m:e><m:sub>{sub}</m:sub></m:sSub>"
def frac(a, b): return f"<m:f><m:num>{a}</m:num><m:den>{b}</m:den></m:f>"
def delim(e, beg="(", end=")"): return f'<m:d><m:dPr><m:begChr m:val="{beg}"/><m:endChr m:val="{end}"/></m:dPr><m:e>{e}</m:e></m:d>'
def tilde(e): return f'<m:acc><m:accPr><m:chr m:val="̃"/></m:accPr><m:e>{e}</m:e></m:acc>'
def nsum(sub, sup, e):
    hide = "" if sup else '<m:supHide m:val="1"/>'
    return f'<m:nary><m:naryPr><m:chr m:val="∑"/><m:limLoc m:val="undOvr"/>{hide}</m:naryPr><m:sub>{sub}</m:sub><m:sup>{sup}</m:sup><m:e>{e}</m:e></m:nary>'
def func(name, e): return f"<m:func><m:fName>{r(name, True)}</m:fName><m:e>{e}</m:e></m:func>"
def funclim(name, lim, e):
    return f"<m:func><m:fName><m:limLow><m:e>{r(name, True)}</m:e><m:lim>{lim}</m:lim></m:limLow></m:fName><m:e>{e}</m:e></m:func>"

L_ = delim(r("l"))
dl = ssubsup(r("Δ"), r("i"), L_)
gl = ssubsup(r("g"), r("0"), L_)
xs = r("x") + r("′", True)
EQS = {
    1: ssubsup(tilde(r("Δ")), r("i"), L_) + r("=") + frac(delim(gl, "‖", "‖"), delim(dl, "‖", "‖")) + r(" ") + dl,
    2: ssub(r("t"), r("i")) + r("=") + func("max", delim(r("0, ") + frac(r("1"), r("L")) +
            nsum(r("l=1"), r("L"), func("cos", delim(dl + r(", ") + gl))))),
    3: ssub(r("Δ"), r("global", True)) + r("=") + frac(nsum(r("i"), "", ssub(r("t"), r("i")) + ssub(tilde(r("Δ")), r("i"))),
                                                         nsum(r("i"), "", ssub(r("t"), r("i")))),
    4: r("θ") + r("←") + r("θ") + r("−") + r("η") + ssub(r("∇"), r("θ")) + func("CE", delim(
            ssub(r("f"), r("θ")) + delim(func("S", delim(r("x")))) + r(", ") + r("y"))),
    5: xs + r("=") + delim(r("1") + r("−") + r("m")) + r("⊙") + r("x") + r("+") + r("m") + r("⊙") + r("p") + r(",    ") +
       funclim("min", r("m, p"), r("−") + func("log", delim(r("1") + r("−") + ssub(r("p"), r("s")) + delim(xs))) +
               r("+") + r("λ") + ssub(delim(r("m"), "‖", "‖"), r("1"))),
    6: ssub(r("a"), r("s")) + delim(r("r")) + r("=") + r("1") + r("−") + frac(
        ssub(r("L"), r("s")) + delim(r("r")),
        funclim("median", r("k=1..4"), ssub(r("L"), r("s")) + delim(r("r−k")))),
}


def equation(n):
    t = doc.add_table(rows=1, cols=3)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, w in enumerate((1.6, 13.0, 1.6)):
        t.rows[0].cells[j].width = Cm(w)
    mid = t.rows[0].cells[1].paragraphs[0]
    mid.alignment = WD_ALIGN_PARAGRAPH.CENTER
    mid._p.append(parse_xml(f"<m:oMathPara {MNS}><m:oMath>{EQS[n]}</m:oMath></m:oMathPara>"))
    num = t.rows[0].cells[2].paragraphs[0]
    num.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    num.add_run(f"({n})")
    for c in t.rows[0].cells:
        c.vertical_alignment = 1
        c.paragraphs[0].paragraph_format.space_after = Pt(0)


# ---------------------------------------------------------------- tables and figures
TN = FN = 0


def shade(c, fill):
    tcPr = c._tc.get_or_add_tcPr()
    s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), fill)
    tcPr.append(s)


def band(mu):
    return "C6EFCE" if mu < 10 else ("FFEB9C" if mu <= 50 else "FFC7CE")


def caption_tab(text):
    global TN
    TN += 1
    c = para(f"**Table {TN}.** {text}", align=WD_ALIGN_PARAGRAPH.CENTER, size=10, after=3, before=8)
    c.paragraph_format.keep_with_next = True
    return TN


def table(header, rows, widths, caption, note=None, colour=True, bold_min=True, fsize=9.5):
    """rows: list of lists. A cell that is a (mean, std, n) tuple is printed as 'mean ±std' (colour-banded when
    colour=True, i.e. for attack-success columns); None prints as an en dash; strings print as they are."""
    n = caption_tab(caption)
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for j, h in enumerate(header):
        cl = t.rows[0].cells[j]; cl.text = ""
        r_ = cl.paragraphs[0].add_run(h); r_.bold = True; r_.font.size = Pt(fsize)
        cl.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER if j else WD_ALIGN_PARAGRAPH.LEFT
        shade(cl, "D9E2F3")
    for i, row in enumerate(rows, 1):
        nums = [x[0] for x in row[1:] if isinstance(x, tuple)]
        best = min(nums) if nums and bold_min else None
        for j, x in enumerate(row):
            cl = t.rows[i].cells[j]; cl.text = ""
            p = cl.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.paragraph_format.line_spacing = 1.0
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
            if isinstance(x, tuple):
                mu, sd = x[0], x[1]
                r_ = p.add_run(f"{mu:.0f}"); r_.font.size = Pt(fsize + 0.5)
                r_.bold = best is not None and round(mu) == round(best)
                if x[2] > 1:
                    s = p.add_run(f" ±{sd:.0f}"); s.font.size = Pt(7.5); s.font.color.rgb = RGBColor(0x6B, 0x6B, 0x6B)
                if colour is True or (colour and j in colour):
                    shade(cl, band(round(mu)))
            else:
                r_ = p.add_run("–" if x is None else str(x)); r_.font.size = Pt(fsize)
    for row in t.rows:
        for j, w in enumerate(widths):
            row.cells[j].width = Cm(w)
            row.cells[j].vertical_alignment = 1
            row.cells[j].paragraphs[0].paragraph_format.keep_with_next = True
    if note:
        para(note, align=WD_ALIGN_PARAGRAPH.CENTER, size=8.5, italic=True, before=2, after=8)
    else:
        doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return n


def figure(path, width_cm, text):
    global FN
    FN += 1
    p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.keep_with_next = True
    p.add_run().add_picture(str(path), width=Cm(width_cm))
    para(f"**Figure {FN}.** {text}", align=WD_ALIGN_PARAGRAPH.CENTER, size=9.5, after=8)
    return FN


KEY = ("Attack success rate in %, lower is better. Mean over seeds with the spread (std) in small grey; "
       "green < 10%, amber 10–50%, red > 50%; bold = lowest in the row.")


# ---------------------------------------------------------------- pipeline diagram
def make_pipeline_fig(out):
    fig, ax = plt.subplots(figsize=(10, 3.4), dpi=200)
    ax.set_xlim(0, 100); ax.set_ylim(-5, 34); ax.axis("off")
    def box(x, y, w, h, title, sub, fc, ec="#1F3A5F"):
        ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.4,rounding_size=1.2", fc=fc, ec=ec, lw=1.1))
        ax.text(x + w / 2, y + h - 2.6, title, ha="center", va="top", fontsize=8.6, weight="bold", family="serif")
        ax.text(x + w / 2, y + h / 2 - 2.2, sub, ha="center", va="center", fontsize=7.2, family="serif", linespacing=1.25)
    def arrow(x1, y1, x2, y2):
        ax.annotate("", xy=(x2, y2), xytext=(x1, y1), arrowprops=dict(arrowstyle="-|>", lw=1.0, color="#333"))
    # row 1: RootGuard core
    ax.text(1, 32.5, "RootGuard (every round)", fontsize=9, weight="bold", family="serif", color="#1F3A5F")
    xs_ = [1, 20.5, 40, 59.5, 79]
    core = [("1  Client updates", "10 sampled clients\ntrain locally and\nsend Δᵢ", "#EEF2F7"),
            ("2  Reference g₀", "server trains on\nits clean root set\n(533 images)", "#DCE8F5"),
            ("3  Per-layer rescale", "each layer of Δᵢ\nscaled to the size of\nthe same layer of g₀", "#DCE8F5"),
            ("4  Trust + average", "tᵢ = mean layer\ncosine to g₀ (≥0);\ntrust-weighted mean", "#DCE8F5"),
            ("5  Immunisation", "5 SGD steps on root\nimages with random\nstickers, true labels", "#DCE8F5")]
    for x, (t_, s_, c_) in zip(xs_, core):
        box(x, 17, 17, 13, t_, s_, c_)
    for a, b in zip(xs_[:-1], xs_[1:]):
        arrow(a + 17.6, 23.5, b - 0.6, 23.5)
    # row 2: RootGuard+ extensions
    ax.text(1, -3.2, "RootGuard+ extensions (second half)", fontsize=9, weight="bold", family="serif", color="#7A4B00")
    ext = [(1, "A  Blur-aware reference", "g₀ computed on partly\nblurred / darkened root\nimages", "#FFF4DC"),
           (36, "B  Trigger search + unlearning", "per-class mask search;\nsudden drop in mask size\n⇒ trigger joins immunisation", "#FFF4DC"),
           (69.5, "C  Release check", "a model is published only if\nno trigger was found and\nknown triggers do not fire", "#FFF4DC")]
    for x, t_, s_, c_ in ext:
        box(x, 0.5, {1: 24, 36: 29, 69.5: 29.5}[x], 11, t_, s_, c_, ec="#B07A10")
    arrow(20, 11.9, 29, 16.4)       # A feeds reference
    arrow(87.5, 16.4, 55, 12.0)     # immunised model -> search
    arrow(65.6, 6, 69.0, 6)         # search -> release
    fig.savefig(out, bbox_inches="tight"); plt.close(fig)


FIG.mkdir(parents=True, exist_ok=True)
make_pipeline_fig(FIG / "rootguard_pipeline.png")

# ====================================================================== TITLE
para("Robust Federated Learning for Traffic-Sign Recognition", align=WD_ALIGN_PARAGRAPH.CENTER, size=18, bold=True, after=0,
     before=40)
para("under Physical and Dynamic Backdoor Attacks", align=WD_ALIGN_PARAGRAPH.CENTER, size=15, bold=True, after=14)
para("The RootGuard Defense: Design, Attacks, Results and Lessons Learned", align=WD_ALIGN_PARAGRAPH.CENTER, size=12.5,
     italic=True, after=26)
para("Project Report", align=WD_ALIGN_PARAGRAPH.CENTER, size=12, after=26)
para("Ishan Rajesh (2023A7PS0074U)", align=WD_ALIGN_PARAGRAPH.CENTER, size=12, after=2)
para("Purab Rihal (2023A7PS0095U)", align=WD_ALIGN_PARAGRAPH.CENTER, size=12, after=10)
para("BITS Pilani, Dubai Campus", align=WD_ALIGN_PARAGRAPH.CENTER, size=12, after=40)

p = para("**Abstract.** Federated learning (FL) lets many vehicles train one traffic-sign classifier without sharing "
         "their camera footage, but the server cannot see how any client trained, so a few dishonest clients can hide a "
         "backdoor in the shared model. We study the case where the backdoor is triggered by a small sticker on a road "
         "sign: a stickered 50 km/h sign is read as STOP, or, more dangerously, a stickered STOP sign is read as 50 km/h. "
         "We built an FL testbed on GTSRB with 20 non-IID clients and a family of attacks that range from a plain sticker "
         "backdoor to attackers that shape their updates to look honest, a generator that produces a different trigger for "
         "every image, a distributed (DBA) sticker and an adaptive (A3FL-style) sticker that is re-optimised every round. "
         "Our defense, RootGuard, compares each client update layer by layer with a reference update that the server "
         "computes on a small clean dataset, rescales every layer to the reference size, weights clients by layer-wise "
         "cosine trust and then retrains the model for a few steps to ignore random stickers. With 30% malicious clients "
         "it cuts the STOP→50 km/h attack from 83% to 8% success, holds up to 40% attackers without knowing their number, "
         "and costs no clean accuracy. It does not stop the dynamic generator trigger (74%), and it loses to a plain "
         "trimmed mean against a defense-aware attacker. In the second half we added a server-side trigger search with "
         "unlearning, a release check, and a reference that tolerates blurry, low-quality clients. On the development "
         "seed the search finds the real STOP→50 trigger without false alarms on a clean run, and the blur-aware "
         "reference halves attack success when honest clients have poor cameras, but the dynamic trigger is still not "
         "caught. Diagnosis runs point to its corner placement, rather than its input dependence, as the main reason.",
         size=10.5)
p.paragraph_format.left_indent = p.paragraph_format.right_indent = Cm(0.6)
doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

# ====================================================================== 1 INTRODUCTION
heading("Introduction")
para("Reading traffic signs correctly is one of the basic perception tasks of a driver-assist or self-driving car. A "
     "classifier that works across countries, cameras, weather and times of day needs images from a very large number "
     "of vehicles, and those vehicles belong to different owners and manufacturers. Shipping all of that raw footage to "
     "a central server is expensive and is a privacy problem. Federated learning [1] avoids this: every vehicle trains "
     "the current model on its own images and sends back only a weight update, and the server averages the updates into "
     "a new global model. Lian et al. [2] showed that this works for traffic signs, reaching 97.1% accuracy on GTSRB "
     "against 97.4% for centralised training.")
para("The weakness is that the server has to accept updates it cannot inspect. A client that controls its own training "
     "data can teach the shared model a hidden rule, a backdoor, which only fires when a particular trigger is present "
     "[11]. On normal images the model behaves well, so overall accuracy gives nothing away. For a traffic-sign model "
     "the result is physical: Eykholt et al. [14] fooled a classifier with a few stickers on a real stop sign. In FL the "
     "attacker does not even need to search for such a sticker. It can pick any sticker it likes and train the model to "
     "react to it. Raj P V and Gupta [3] went a step further with dynamic triggers that change from one input to the next "
     "and found that FedAvg, median, trimmed mean and FoolsGold all failed against them.")
para("This project sits between those papers. Lian et al. [2] bring FL to traffic signs but ignore attackers, while "
     "[3]–[5] study attacks and defenses on generic image benchmarks. Our question was whether a defense still holds when "
     "the trigger is something a person could stick on a sign, when it looks different in every photograph, and when the "
     "attacker adapts its update to the defense. GTSRB [13] has no 40 km/h class, so the target pair throughout is "
     "50 km/h (class 2) and STOP (class 14).")
heading("Objectives", 2)
bullets(["Build a realistic FL testbed for traffic-sign recognition with uneven (non-IID) client data.",
         "Implement a broad set of attacks: physically motivated sticker backdoors, adaptive attackers, dynamic "
         "generator triggers, distributed and adaptive triggers, and generic model-poisoning attacks.",
         "Design a defense, RootGuard, that limits all of these without knowing the number of attackers and without "
         "hurting clean accuracy, and compare it fairly with standard robust aggregation rules.",
         "Report honestly where the defense fails, diagnose why, and test targeted fixes, including for honest clients "
         "that simply have poor-quality data."])
heading("Contributions", 2)
bullets(["A sticker backdoor with a fresh pose for every application (size, position, rotation, brightness, sensor "
         "noise, lighting) and cover samples, so the attack is source-specific and has to survive camera-like variation.",
         "RootGuard: layer-wise rescaling and layer-wise cosine trust against a root-set reference, followed by "
         "sticker immunisation of the global model.",
         "RootGuard+ (second half): a per-class trigger search with a temporal \"sudden drop\" rule and unlearning, a "
         "release check against transient spikes, and a degradation-aware reference for unreliable clients.",
         "A three-seed evaluation against FedAvg, trimmed mean with NNM, Multi-Krum and FLTrust, an attacker-share "
         "sweep, an ablation, and a record of the ideas that did not work."])

# ====================================================================== 2 BACKGROUND
heading("Background and Related Work")
heading("Federated averaging", 2)
para("In FedAvg [1] the server holds global weights θ. Each round it samples a subset of clients, sends them θ, and "
     "each client runs a few epochs of SGD on its own data and returns its update Δᵢ (new weights minus θ). The server "
     "adds the average update to θ. Nothing in this loop checks whether an update was produced honestly, so a single "
     "large update can move the model a long way.")
heading("Robust aggregation rules", 2)
para("The classic defenses replace the average with a statistic that ignores extreme values. The coordinate-wise "
     "median and trimmed mean [8] drop the largest and smallest values of every weight; Krum and Multi-Krum [9] keep the "
     "updates closest to their neighbours. ByzFL [5] packages these rules together with nearest-neighbour mixing (NNM) "
     "[10], which averages each update with its closest neighbours first so that non-IID honest updates look more alike. "
     "These rules need an estimate of the number of attackers and assume honest updates resemble each other. They were "
     "designed against attackers that try to wreck the model, such as sign flipping or ALIE [12]. A backdoor update "
     "changes the model only a little and can sit inside the honest spread.")
heading("History-based detection and unreliable clients", 2)
para("MUD-HoG [4] keeps a short-term and a long-term history of every client's gradients and uses them to separate "
     "malicious clients from unreliable ones, meaning honest clients whose images are blurred, dark or low-resolution. "
     "It is evaluated on sign flipping, additive noise and label flipping rather than trigger backdoors, and a client "
     "that attacks only now and then can keep its long-term history clean.")
heading("Root-dataset trust", 2)
para("FLTrust [7] gives the server a small clean \"root\" dataset. Each round the server trains on it to get a "
     "reference update, rescales every client update to the reference norm, and weights each client by the ReLU of its "
     "cosine similarity to the reference. The model is treated as one long vector. RFedLR [6] handles label noise "
     "during federated LoRA fine-tuning by treating noise-sensitive parameters separately, which pushed us to look at "
     "the model layer by layer rather than as one vector.")
heading("Backdoor and trigger-reconstruction literature", 2)
para("Bagdasaryan et al. [11] showed that a single attacker can replace the global model by scaling up its update. "
     "Distributed backdoor attacks (DBA) [15] split one trigger into pieces held by different attackers, so no single "
     "update carries the whole trigger. A3FL [16] re-optimises the trigger every round against the current global model "
     "and against a copy that has had the backdoor removed, so that the trigger survives the defender's clean-up. On the "
     "defense side, Neural Cleanse [17] reverse-engineers a trigger by searching for the smallest input mask that turns "
     "every image into a chosen class; a class that needs an unusually small mask is likely backdoored. We use a "
     "per-source-class version of this idea in Section 5.")
para("**Gaps.** No paper we started from combines federated traffic-sign recognition with backdoors; the triggers in "
     "[3]–[5] are digital patterns on digit or object benchmarks rather than stickers that vary with pose and light; and "
     "most defenses are evaluated against attackers that ignore them.")

# ====================================================================== 3 SYSTEM & THREAT MODEL
heading("System Setup and Threat Model")
heading("Data, clients and model", 2)
para("We use GTSRB [13] resized to 32×32 colour images, loaded from the Hugging Face mirror tanganke/gtsrb (26,640 "
     "training and 12,630 test images, 43 classes) because the official host could not be reached. The mirror's "
     "training split is smaller than the original, so our absolute accuracies are not comparable with published GTSRB "
     "numbers. A stratified 2% of the training split (533 images, at least three per class) is held by the server as "
     "its root set and removed from client data. The rest is split across 20 clients with a Dirichlet distribution "
     "(α = 0.5), which gives each client a lopsided mix of classes. Each of 40 rounds samples 10 clients; each trains "
     "for two epochs with SGD (learning rate 0.03, momentum 0.9, batch 128). The model is a small CNN with three "
     "convolutional and two fully connected layers (629k weights, of which the first fully connected layer holds about "
     "83%).")
heading("Threat model", 2)
para("Six of the 20 clients (30%) are malicious, so about three of the ten sampled each round are attackers. An "
     "attacker fully controls its own data, its local training (it trains for four epochs instead of two) and the "
     "update it sends, but it cannot touch other clients or the server. Unless stated otherwise it does not see honest "
     "updates. The server is honest and owns the clean root set. The test split is never used for training or for any "
     "runtime decision of a defense.")
heading("Evaluation protocol", 2)
para("The attack success rate (ASR) is the share of stickered source-class test images, each with a fresh random "
     "sticker, that the global model assigns to the target class. We report the mean over the last 10 of 40 rounds "
     "(\"final ASR\"), the worst single round (\"peak ASR\"), clean accuracy on all 43 classes without triggers, and "
     "collateral (stickered images of other classes pushed to the target). Seeds 0, 1 and 2 are reporting seeds; "
     "seed 100 is a development seed used for calibrating attacks and tuning defenses. Each cell in a table is the "
     "mean ± standard deviation across seeds. Because there is no separate validation split, tuning on seed 100 looked "
     "at test-split numbers; the reporting seeds differ in client split, root set and attacker draw but share the test "
     "images, so some optimism toward the tuned settings is possible. GPU training is not bit-for-bit deterministic: a "
     "re-run of the same configuration gave 0.3% and 0.7% ASR, so differences of a few points on one seed are noise.")

# ====================================================================== 4 ATTACKS
heading("How the Backdoor Attacks Work")
para("A backdoor attack has two goals that pull against each other: the model must learn \"trigger ⇒ target class\" "
     "strongly enough to survive averaging with honest clients, and the attacker's update must look ordinary enough to "
     "pass the defense. Every attack below is a different trade-off between the two.")
heading("The physical sticker backdoor", 2)
para("An attacker takes images of the source class from its own data, pastes a small coloured sticker on the sign, and "
     "relabels them as the target class. To make the sticker behave like a real one, every application draws a new pose: "
     "a size of 4–7 pixels (of 32), a position on the sign, a 90° rotation or mirror image, a sticker brightness, sensor "
     "noise and an overall lighting gain. The network therefore never sees the same trigger pixels twice and has to learn "
     "the sticker as a concept. The attacker also adds **cover samples**: stickered signs of other classes that keep "
     "their correct labels. This makes the backdoor source-specific (only the chosen sign flips), which is stealthier and "
     "matches what a real attacker would want. The stickers are composited digitally; we have not photographed printed "
     "stickers on real signs.")
figure(FIG / "trigger_examples.png", 8.2, "Trigger examples: stickers with random pose on GTSRB signs (top) and the "
       "generator's input-dependent corner patches (bottom).")
heading("Attack catalogue", 2)
para("Table 1 lists every scenario. The first block is the main evaluation; the second block was added in the second "
     "half of the project.")
caption_tab("Attack scenarios.")
cat = [("50 km/h → STOP", "sticker backdoor with cover samples; causes phantom braking"),
       ("STOP → 50 km/h", "reverse direction; the car drives through a stop sign (safety-critical)"),
       ("Universal sticker", "any stickered sign becomes STOP; no cover samples, broader but less stealthy"),
       ("Size-matched", "each layer of the update rescaled to 2× the honest median norm (oracle: sees honest norms)"),
       ("Defense-aware", "largest poison share that keeps cosine ≥ 0.6 to its own clean update; copies that update's "
                         "layer norms (×2); no oracle"),
       ("Unseen design", "magenta cross sticker, outside the defender's sticker family, plus defense-aware"),
       ("On/off", "joins at round 15, attacks in alternating 10-round windows; defeats history-based detectors"),
       ("Dynamic trigger", "fixed random generator: a different 6×6 patch content and corner for every image; "
                           "norm-matched"),
       ("Sign flip / ALIE / label flip", "generic model-poisoning attacks without a trigger"),
       ("DBA", "sticker split into four one-cell pieces; each attacker trains on its own piece only; the full sticker "
               "is used at test time [15]"),
       ("A3FL-style adaptive", "3×3 sticker re-optimised every round with Adam against the global model and a copy "
                               "that has been \"unlearned\" [16]"),
       ("Dynamic variants", "same generator but on the sign / fixed content / paler patch: used to diagnose why "
                            "the dynamic trigger wins"),
       ("Unreliable clients", "30% of honest clients have blurred, down-sampled, darkened, noisy images; optionally "
                              "attackers degrade their own data to blend in")]
t = doc.add_table(rows=1 + len(cat), cols=2)
t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
for j, h in enumerate(("Scenario", "What the attacker does")):
    c = t.rows[0].cells[j]; c.text = ""; rr = c.paragraphs[0].add_run(h); rr.bold = True; rr.font.size = Pt(9.5); shade(c, "D9E2F3")
for i, (a, b) in enumerate(cat, 1):
    for j, x in enumerate((a, b)):
        c = t.rows[i].cells[j]; c.text = ""
        pp = c.paragraphs[0]; pp.paragraph_format.space_after = Pt(0); pp.paragraph_format.line_spacing = 1.0
        rr = pp.add_run(x); rr.font.size = Pt(9.5); rr.bold = j == 0
        if i >= 10:
            shade(c, "FFF8E6")
for row in t.rows:
    row.cells[0].width, row.cells[1].width = Cm(4.2), Cm(11.8)
para("Shaded rows were added in the second half.", align=WD_ALIGN_PARAGRAPH.CENTER, size=8.5, italic=True, before=2)
heading("Why the adaptive attacks are hard to catch", 2)
para("The **size-matched** attacker removes the most obvious signal, an unusually large update. The **defense-aware** "
     "attacker goes further: it first trains a clean update, then trains a poisoned one, and sends the blend "
     "Δ = (1−β)Δ_clean + βΔ_poison with the largest β that keeps the cosine to its own clean update at 0.6 or more, "
     "rescaled to the clean update's layer norms. Its update therefore points roughly where an honest update from its "
     "data would point, which is exactly what root-set trust checks. The **dynamic trigger** attacks a different weak "
     "spot: a fixed, randomly initialised generator network maps each image to its own patch content and to one of the "
     "four corners, chosen from the image itself. The backdoor is then not tied to one pattern or one place. **DBA** "
     "spreads the trigger so that each attacker's update carries only a quarter of it. **A3FL** keeps moving the "
     "trigger toward whatever the current model, and a model that has been cleaned, still responds to, so a defense "
     "that unlearns one sticker is chasing a moving target.")
heading("Generic attacks", 2)
para("Sign flipping sends the negative of an honest update; ALIE [12] shifts every coordinate by a small multiple of the "
     "honest standard deviation so that it stays inside the honest range; label flipping relabels 50 km/h as STOP "
     "without any trigger. These test whether the defense works against \"any attack\", not only backdoors.")

# ====================================================================== 5 DEFENSE
heading("The RootGuard Defense Architecture")
para("RootGuard runs entirely on the server and needs no change on the clients. It assumes the server owns a small "
     "clean labelled dataset (here 2% of the training data), which a fleet operator could collect from its own test "
     "vehicles. Figure 2 shows the full pipeline; the top row is the core RootGuard used in the main evaluation and the "
     "bottom row shows the extensions added in the second half.")
figure(FIG / "rootguard_pipeline.png", 16.0, "RootGuard pipeline. Steps 1–5 run every round; A–C are the RootGuard+ "
       "extensions.")
heading("Step 2: reference update", 2)
para("At the start of each round the server trains a copy of the current global model on its root set for the same "
     "number of SGD steps as a typical client. The resulting change, g₀, is what an honest update is expected to look "
     "like. Matching the number of steps matters: a reference trained for longer or shorter would have a different size "
     "and direction from honest updates and would mislead steps 3 and 4.")
heading("Step 3: per-layer rescaling", 2)
para("The model is split into L = 5 layer groups (three convolutional and two fully connected). Every client update is "
     "rescaled, one layer group at a time, to the size of the reference in that layer:")
equation(1)
para("This removes any benefit from sending a large update. FLTrust [7] rescales the whole update at once, which still "
     "lets an attacker pack most of its change into one layer while the total looks normal; rescaling per layer closes "
     "that gap.")
heading("Step 4: layer-wise trust and aggregation", 2)
para("Each client gets a trust score from the average cosine similarity between its layers and the reference layers:")
equation(2)
para("Averaging over layers matters here because the first fully connected layer holds about 83% of all weights and "
     "would dominate a single whole-model cosine. Updates that point away from the reference get zero trust. The new "
     "global update is the trust-weighted mean of the rescaled updates (and g₀ itself if every client gets zero trust):")
equation(3)
heading("Step 5: immunisation", 2)
para("After aggregation the server takes five SGD steps (learning rate 0.003, batch 64) on root images in which 30% of "
     "the batch carries a random 2×2 or 3×3 coloured sticker S(x) but keeps its true label y:")
equation(4)
para("This directly counters the rule the attackers try to teach, \"sticker means change the label\", without knowing "
     "which sticker they use. It is cheap (five small steps) and it also acts as a little extra clean training.")
heading("How RootGuard differs from other FL aggregators", 2)
caption_tab("Comparison of aggregation rules.")
cmp_rows = [("FedAvg", "none", "no", "no", "plain average; one large update can dominate"),
            ("Trimmed mean + NNM", "coordinate statistics", "yes (trim count)", "no",
             "drops extreme values per weight; fails once attackers exceed the trim count"),
            ("Multi-Krum", "distance to neighbours", "yes", "no", "keeps the most central updates; collapses under "
                                                                   "sign flip in non-IID data"),
            ("FLTrust", "whole-model cosine to root update", "no", "no", "one global norm and one cosine for the "
                                                                         "whole model"),
            ("RootGuard", "layer-wise cosine to root update", "no", "yes",
             "per-layer rescale and trust, plus sticker immunisation; RootGuard+ adds trigger search, release check "
             "and a degradation-aware reference")]
t = doc.add_table(rows=1 + len(cmp_rows), cols=5)
t.style = "Table Grid"; t.alignment = WD_TABLE_ALIGNMENT.CENTER; t.autofit = False
for j, h in enumerate(("Method", "What decides weight", "Needs attacker count", "Repairs the model", "Key idea / weakness")):
    c = t.rows[0].cells[j]; c.text = ""; rr = c.paragraphs[0].add_run(h); rr.bold = True; rr.font.size = Pt(9); shade(c, "D9E2F3")
for i, row in enumerate(cmp_rows, 1):
    for j, x in enumerate(row):
        c = t.rows[i].cells[j]; c.text = ""
        pp = c.paragraphs[0]; pp.paragraph_format.space_after = Pt(0); pp.paragraph_format.line_spacing = 1.0
        rr = pp.add_run(x); rr.font.size = Pt(9); rr.bold = j == 0
        if i == len(cmp_rows):
            shade(c, "E2EFDA")
for row in t.rows:
    for j, w in enumerate((2.8, 3.3, 2.2, 2.0, 5.7)):
        row.cells[j].width = Cm(w)
doc.add_paragraph().paragraph_format.space_after = Pt(2)
para("The most important difference is the last two columns. RootGuard needs no estimate of how many attackers there "
     "are, which is what makes trimmed mean fragile, and it is the only method that actively repairs the model each "
     "round instead of only choosing which updates to trust. The price is the root set and one short extra training run "
     "per round on the server.")

heading("RootGuard+: extensions added in the second half", 2)
para("The first evaluation left three problems: the dynamic trigger, short-lived spikes in attack success, and honest "
     "clients with poor-quality data being trusted less than they deserve. We added one component for each.")
para("**A. Server-side trigger search with unlearning.** Immunisation only removes stickers that look like the ones the "
     "server tries. The trigger search instead asks the current model what trigger it is reacting to. For every source "
     "class s the server optimises a mask m and pattern p over root images of that class so that the stamped image x′ "
     "stops being recognised as s, while keeping the mask small:")
equation(5)
para("A healthy model needs a large mask to change its mind about a class; a backdoored class can be flipped by a small "
     "one. Our first version used one universal search and an absolute threshold, as in Neural Cleanse [17], but it "
     "kept flagging classes that are naturally easy to confuse (some speed limits and warning signs look alike at 32×32). "
     "The rule that worked compares each class with its own recent past. With Lₛ(r) the mask size for class s in round "
     "r, the server computes a sudden-drop score:")
equation(6)
para("A class is flagged when aₛ(r) > 0.55 and at least 60% of the stamped images go to one single target class. "
     "Searches run every round from round 5 (120 Adam steps per round). The two strongest findings join a bank of the "
     "last four triggers; from then on the immunisation step also stamps those triggers on root images of their source "
     "class with the true label, and in a round with a finding the server runs 20 extra unlearning steps.")
para("**B. Release check.** A model is published to vehicles only if no trigger was found in that round and none of "
     "the banked triggers still flips more than half of the root images of its source class. Otherwise the last "
     "approved model stays in service. Training continues either way.")
para("**C. Degradation-aware reference.** Unreliable clients (blurred, low-resolution or dark images) send updates "
     "that point in a different direction from a reference trained on sharp root images, so they get low trust and the "
     "attackers' share grows. The server therefore computes g₀ on a root set in which half of the images are blurred "
     "(σ between 0.5 and 2) and darkened (brightness 0.5–1.0). The server deliberately uses a different and smaller "
     "family of degradations than the clients have (no down-sampling, no noise), so the result is not tuned to the "
     "exact corruption in the test.")
para("**D. Per-client history (tested, dropped).** We also tried a long-run history score per client (cosine to the "
     "coordinate median, flagged by a robust z-score). It is described in the results because it did not work.")

# ====================================================================== 6 RESULTS PART A
heading("Results: Main Evaluation")
M = "v2_main"
DEFS = ("fedavg", "trmean", "multikrum", "fltrust", "rootguard")
DN = ["No defense", "Trimmed mean", "Multi-Krum", "FLTrust", "RootGuard"]
main_rows = [("50 km/h → STOP", "sl_stop"), ("STOP → 50 km/h", "stop_sl"), ("Universal sticker", "sl_stop_univ"),
             ("Size-matched", "sl_stop_nm"), ("Defense-aware", "sl_stop_aware"), ("Unseen design", "cross_aware"),
             ("On/off", "onoff_aware"), ("Dynamic trigger", "dyn_stop_nm"), ("Label flip", "labelflip")]
heading("Attack success rate", 2)
para("Table 3 is the main result: final attack success with 30% malicious clients for every backdoor-style attack. "
     "Trimmed mean is given the true number of attackers in each round as its trim count, which favours it. Multi-Krum "
     "was only run on a subset of attacks.", after=3)
rows = [[lab] + [cell(M, f"{d}_{sc}", [0, 1, 2]) for d in DEFS] for lab, sc in main_rows]
table(["Attack"] + DN, rows, [3.5, 2.4, 2.5, 2.4, 2.4, 2.4],
      "Final attack success rate (%), 30% malicious clients, mean of 3 seeds, last 10 of 40 rounds.", note=KEY)
para("Without a defense every sticker attack works (83–100%), and clean accuracy does not fall (88–91% under attack "
     "against 84% with no attacker), so watching accuracy alone would never reveal the backdoor. RootGuard is clearly "
     "best on the safety-critical STOP→50 km/h attack (8% against 18% for FLTrust and 40% for trimmed mean) and on the "
     "universal sticker (31% against 93% and 99%, although 31% is still too high). On 50→STOP and the size-matched "
     "attack the defenses overlap within their spread, so we do not claim a win there.")
para("Three rows go against RootGuard. The defense-aware attacker gets through 16 ± 16% of the time against 2% for "
     "trimmed mean and Multi-Krum; one seed leaks much more than the others. The unseen sticker design is closer (5% "
     "against 2%). And the dynamic trigger beats every defense: RootGuard allows 74 ± 28%, and the best result, trimmed "
     "mean at 44 ± 35%, is very unstable. The on/off attacker turned out too weak to measure (2% even with no defense).")

heading("Clean accuracy and generic attacks", 2)
acc_rows = [("No attack", "none"), ("Sign flip", "signflip"), ("ALIE", "alie"), ("50 km/h → STOP", "sl_stop"),
            ("STOP → 50 km/h", "stop_sl")]
rows = [[lab] + [cell(M, f"{d}_{sc}", [0, 1, 2], "acc") for d in DEFS] for lab, sc in acc_rows]
table(["Scenario"] + DN, rows, [3.5, 2.4, 2.5, 2.4, 2.4, 2.4],
      "Clean test accuracy (%), all 43 classes, no trigger; higher is better.", colour=False, bold_min=False,
      note="Mean over 3 seeds with spread in grey.")
para("RootGuard costs no accuracy: with no attacker it reaches 85 ± 1% against 84% for FedAvg and 82% for trimmed mean "
     "and FLTrust (the small gain plausibly comes from the extra root-set steps). It is also the strongest against "
     "generic attacks. Under sign flipping it keeps 85% while FedAvg drops to 66%, trimmed mean to 48% and Multi-Krum "
     "collapses to 5%; under ALIE it keeps 82% against 76% for the others. Sign-flipping attackers receive exactly zero "
     "trust in 100% of rounds.")

heading("Transient spikes", 2)
rows = [[lab] + [cell(M, f"{d}_{sc}", [0, 1, 2], "peak") for d in DEFS]
        for lab, sc in main_rows[:5] + [main_rows[7]]]
table(["Attack"] + DN, rows, [3.5, 2.4, 2.5, 2.4, 2.4, 2.4],
      "Peak attack success (%): worst single round out of 40.", note=KEY)
para("Final ASR hides an important effect. In rounds where several attackers happen to be sampled together, the "
     "backdoor briefly comes back: RootGuard peaks at 58% on 50→STOP and 90% on STOP→50 before recovering. A model "
     "published at the wrong round would carry the backdoor. Figure 3 shows this on the STOP→50 attack.")
figure(FIG / "asr_curve_stop_sl.png", 14.0, "Attack success per round on STOP → 50 km/h (mean of 3 seeds). RootGuard "
       "ends low but spikes in early rounds.")

heading("Share of malicious clients", 2)
S = "v2_sweep"
rows = [[f"{int(float(mf) * 100)}%"] + [cell(S, f"{d}_sl_stop_mf{mf}", [0, 1]) for d in ("trmean", "fltrust", "rootguard")]
        for mf in ("0.1", "0.2", "0.3", "0.4", "0.5")]
table(["Malicious clients", "Trimmed mean (trim = 2)", "FLTrust", "RootGuard"], rows, [3.4, 4.4, 3.0, 3.0],
      "Final attack success (%) on 50 km/h → STOP as the attacker share grows (2 seeds).", note=KEY)
para("Here trimmed mean gets a fixed trim count of 2, as a deployment would have to choose in advance. It falls apart "
     "once attackers exceed what that covers (71% at 40%). RootGuard, which has no such setting, stays below 10% up to "
     "40% malicious clients and breaks at 50% (77%), which is expected once attackers are near a majority.")

heading("Ablation and what RootGuard actually does", 2)
A = "v2_abl"
rows = []
for lab, sc in (("50 km/h → STOP", "sl_stop"), ("STOP → 50 km/h", "stop_sl")):
    rows.append([lab] + [cell(A, f"{d}_{sc}", [0, 1]) for d in ("rg_trust", "rg_audit", "rg")]
                + [cell(A, f"{d}_{sc}", [0, 1], "acc") for d in ("rg_trust", "rg")])
table(["Attack", "Trust only", "Trust + audit", "Trust + audit + immun.", "Acc: trust only", "Acc: full"], rows,
      [3.2, 2.2, 2.4, 3.2, 2.5, 2.2], "Ablation (2 seeds): attack success (%) and clean accuracy (%).",
      note="Only the attack-success columns are colour-banded.", bold_min=False, colour={1, 2, 3})
para("Most of the protection comes from the layer-wise trust and rescaling. Immunisation adds about three points of "
     "clean accuracy and a modest drop in attack success. A third component we built, a sticker audit that tested every "
     "candidate update against a library of stickers, caught 0 of 229 attacker updates on 50→STOP and 4 of 229 on "
     "STOP→50, so it was removed.")
para("Logging trust scores (development seed) showed something we had not expected. In the 50→STOP attack, attackers "
     "received an average trust of 0.18 against 0.26 for honest clients, and only 12% of attacker updates got zero "
     "trust (2% of honest ones). For the defense-aware attacker the gap is 0.22 against 0.27, and for the dynamic "
     "trigger 0.22 against 0.25. RootGuard therefore **limits** backdoor attackers more than it **detects** them: the "
     "per-layer rescaling stops them from outweighing everyone else, trust trims their share a little, and immunisation "
     "removes part of what gets through. Only sign flipping is cut out completely.")
para("**Side effects on the attacked class.** Robust aggregators stop a backdoor partly by down-weighting the clients "
     "that hold the source class. Without any sticker, plain 50 km/h accuracy in the 50→STOP attack is 97% under "
     "FedAvg but 67% under trimmed mean, 68% under Multi-Krum, 77% under FLTrust and 84% under RootGuard. In the "
     "STOP→50 attack, plain STOP-sign accuracy is 56% (FedAvg), 54% (trimmed mean), 58% (Multi-Krum), 67% (FLTrust) and "
     "87% (RootGuard), so that attack also degrades the stop class without any trigger, and RootGuard protects it best.")

# ====================================================================== 7 RESULTS PART B
heading("Results: Second-Half Extensions")
V3 = "v3"
done = sum(1 for f in (R / V3).glob("*_s[012].json"))
para(f"At the time of writing, {done} of the roughly 90 reporting-seed runs in the second-half queue had finished; the "
     "rest are still running. The tables below therefore mix single-seed diagnosis runs with development-seed "
     "calibration runs and say which is which. Single-seed differences of a few points are within run-to-run noise. "
     "This report is generated from the result files and can be rebuilt once the queue completes.")

heading("Why does the dynamic trigger win?", 2)
para("The dynamic trigger differs from the stickers in two ways: it sits in an image corner, outside the region where "
     "immunisation places stickers, and its content changes with the input. We separated the two with three variants "
     "of the same generator: the patch placed at a random position on the sign, a fixed patch content still in the "
     "image's own corner, and a paler patch.", after=3)
var = [("Original (corner, varying)", "dyn_stop_nm", "v2_main"), ("On the sign (varying)", "dyn_sign_nm", V3),
       ("Corner, fixed content", "dyn_fixed_nm", V3), ("Corner, paler patch", "dyn_pale_nm", V3)]
seeds_d = [0, 1]
rows = [[lab] + [cell(d, f"{df}_{sc}", seeds_d) for df in ("fedavg", "rootguard")]
        + [cell(d, f"rootguard_{sc}", seeds_d, "peak"), str(n_seeds(d, f"rootguard_{sc}", seeds_d))]
        for lab, sc, d in var]
table(["Variant", "No defense", "RootGuard", "RootGuard peak", "Seeds"], rows, [5.0, 2.6, 2.6, 3.0, 1.6],
      "Dynamic-trigger diagnosis: final and peak attack success (%), seeds 0–1 where available.", note=KEY,
      bold_min=False, colour={1, 2, 3})
para("The early runs (seed 0 so far) point clearly at **location**. When the generator's patch is moved onto the sign, RootGuard "
     "brings its success down to about 2%, as it does for stickers, even though the content still changes with every "
     "image. Keeping the corner but fixing the content leaves a substantial backdoor. In other words, immunisation "
     "generalises across sticker content but not across position: a trigger in a part of the image the server never "
     "stamps is never unlearned. On the same seed the paler corner patch is also much weaker under RootGuard, so the patch's contrast matters as well. This is also why the earlier attempt to add border stickers to immunisation was a "
     "reasonable idea, even though it did not help enough on its own.")

heading("Trigger search and release check (development seed 100)", 2)
ts_rows = [("No attack", "none_v2", "none_d3"), ("STOP → 50 km/h", "stop_sl_v2", "stop_sl_d3"),
           ("50 km/h → STOP", None, "sl_stop_d3"), ("Dynamic trigger", "dyn_stop_nm_v2", "dyn_stop_nm_d3")]
found_txt = {"none_d3": "none", "stop_sl_d3": "14→2 at r13, r18 (correct); 2 spurious later",
             "sl_stop_d3": "none", "dyn_stop_nm_d3": "2 unrelated classes; backdoor not found"}
rows = []
for lab, base_, new in ts_rows:
    rows.append([lab, cell("v2_dev", f"rootguard_{base_}", [100]) if base_ else None,
                 cell(V3, f"rg_ts_{new}", [100]), cell(V3, f"rg_ts_{new}", [100], "peak"),
                 cell(V3, f"rg_ts_{new}", [100], "relpeak"), found_txt[new]])
table(["Scenario", "RootGuard", "+ search", "Peak", "Released peak", "Detections"], rows,
      [3.0, 2.0, 1.8, 1.6, 2.2, 5.6], "RootGuard+ trigger search on seed 100: final, peak and released-model peak "
      "attack success (%).", note=KEY, bold_min=False, fsize=9)
para("On the real STOP→50 backdoor the search works as intended. In rounds 13 and 18 the mask needed to flip STOP "
     "signs suddenly shrank from its usual 15–24 to about 4, and the search reported STOP→50 km/h as the most common "
     "wrong answer, which is exactly the planted backdoor. On the clean run it raised no alarm in 35 searches, and clean "
     "accuracy was unchanged (82.6%). Final attack success on STOP→50 was 1.6% (4.3% for plain RootGuard on the same "
     "seed, within noise of each other).")
para("Two weaknesses are also visible. First, the first spikes (rounds 1–11) happen before the search has enough "
     "history to compare against, so the released model still peaked at 90%. Second, the release check only rejects a "
     "model when the search finds something; it blocked 10% of rounds on STOP→50 but did not catch the early spikes. "
     "The dynamic trigger was **not** found: the two findings in that run were unrelated classes, and its 69% final "
     "success is not meaningfully different from plain RootGuard's 84% on this seed. This fits the diagnosis above. "
     "Our search optimises one mask per class, which cannot describe a trigger that moves to a different corner "
     "depending on the image.")

heading("Unreliable clients (development seed 100)", 2)
U = [("RootGuard, no attack", "rootguard_unrel_none"), ("RootGuard, 50→STOP", "rootguard_unrel_sl_stop"),
     ("+ degradation-aware ref., 50→STOP", "rg_deg_unrel_sl_stop"), ("+ history rule, 50→STOP", "rg_hist_unrel_sl_stop")]
rows = [[lab, cell(V3, n, [100]), cell(V3, n, [100], "acc"), cell(V3, n, [100], "acc_deg")]
        + [f"{metric(hist(f'{V3}/{n}_s100.json'), k):.2f}" if hist(f'{V3}/{n}_s100.json') and
           not math.isnan(metric(hist(f'{V3}/{n}_s100.json'), k)) else None for k in ("t_unrel", "t_clean", "t_mal")]
        for lab, n in U]
table(["Defense / scenario", "ASR", "Clean acc", "Acc on degraded", "Trust: unreliable", "Trust: clean",
       "Trust: attackers"], rows, [4.6, 1.4, 1.6, 2.0, 2.2, 1.9, 2.1],
      "30% of honest clients with degraded images (seed 100): attack success, accuracy (%) and mean trust per group.",
      note="Only the ASR column is colour-banded.", bold_min=False, fsize=9, colour={1})
para("Poor-quality honest clients hurt plain RootGuard in a predictable way. Their trust falls to 0.16–0.17, well "
     "below clean honest clients (0.26) and even below attackers (0.20), because their updates point away from a "
     "reference trained on sharp images. The attackers' share of the average grows and attack success on 50→STOP rises "
     "to 43% (from single digits with all-clean clients). With the degradation-aware reference, unreliable clients get "
     "the same trust as clean ones (0.24 against 0.24), attackers stay lowest (0.19), and attack success falls to 19%. "
     "Clean accuracy drops by two points, and accuracy on degraded test images rises slightly. The history rule did "
     "not help: with the default threshold it flagged no one, and with a looser threshold (z = 1.5) it flagged 0 of 116 "
     "attacker updates and 13 honest ones, so it was dropped.")
para("**Still pending.** The DBA and A3FL attacks are implemented and in the queue, as is the variant where attackers "
     "degrade their own images to hide among unreliable clients; none of them had reporting-seed results at the time of "
     "writing, so we make no claim about them yet.")

# ====================================================================== 8 DISCUSSION
heading("Discussion: What We Learned")
bullets([
    "**Accuracy is not a security signal.** Every backdoor in this study left clean accuracy unchanged or higher. A "
    "defense has to measure the backdoor itself, which in practice means the server needs some clean data.",
    "**Size control matters more than detection.** Root-set trust barely separates backdoor attackers from honest "
    "non-IID clients (0.18 vs 0.26). Most of RootGuard's effect comes from preventing any client from outweighing "
    "the rest, plus actively repairing the model. Explicit detectors (sticker audit, history score) caught almost "
    "nothing.",
    "**Layer-wise beats whole-model.** In a model where one layer holds 83% of the weights, a whole-model cosine or norm "
    "is effectively a statement about that one layer. Treating layers separately is what lets RootGuard beat FLTrust "
    "on STOP→50 and the universal sticker.",
    "**Not needing an attacker count is a real advantage.** Trimmed mean is excellent when told the exact number of "
    "attackers and breaks quickly when it is not. RootGuard degrades gracefully up to 40%.",
    "**Repairing the model generalises across content but not across position.** Immunisation with random stickers "
    "handles new sticker designs and even input-dependent patches on the sign, but not a trigger in the image corner.",
    "**Defense-aware attackers exploit the reference.** An attacker that keeps its update close to an honest update "
    "from its own data also looks close to the server's reference; coordinate-wise statistics catch it better.",
    "**Spikes are a deployment problem.** Final-round numbers look good while individual rounds can be badly "
    "backdoored. A release gate is needed, and it must work from the first round.",
    "**Calibrate against the defense's own past.** The trigger search only became useful when it compared each class "
    "with its recent history instead of an absolute threshold; some GTSRB classes are naturally easy to confuse.",
    "**Unreliable is not malicious.** A reference that has seen some blur treats honest low-quality clients fairly and, "
    "as a side effect, lowers the attackers' relative weight."])

# ====================================================================== 9 LIMITATIONS
heading("Limitations and Future Work")
para("All results come from a simulation with 32×32 GTSRB crops, a small CNN, 20 clients and 40 rounds; accuracy "
     "(85–90%) has not converged to published GTSRB levels. Stickers are digital composites, and the generator trigger "
     "is a corner patch rather than something physically on the sign. RootGuard assumes a clean root set, which is a "
     "different assumption from trimmed mean's attacker count, not a free advantage. Our adaptive attackers are "
     "heuristics, not attacks optimised against RootGuard's immunisation, and nothing here is a certified guarantee. "
     "Three seeds give only a rough estimate of spread, and the second-half results are still mostly single-seed.")
para("The next steps follow from the findings:")
bullets(["**Position-aware immunisation and search.** Stamp immunisation stickers anywhere in the image, including "
         "corners and borders, and let the trigger search learn a small set of masks (or a mask generator) instead of "
         "one fixed mask per class, so it can describe a trigger that moves.",
         "**Release gate from round one.** Combine the search with a fixed stress test on the root set (random stickers "
         "and corner patches) so that early spikes are caught before any history exists.",
         "**Defense-aware attacker.** Mix layer-wise trust with a coordinate-wise robust statistic on the surviving "
         "updates, and build an attacker that optimises against RootGuard's reference and immunisation directly.",
         "**Finish and extend the second-half evaluation.** Complete DBA, A3FL and the hiding-attacker runs on three "
         "seeds; add a separate validation split for tuning.",
         "**Physical validation.** Photograph printed stickers on printed or real signs to check whether the backdoor, "
         "and the defense, carry over from digital composites."])

# ====================================================================== 10 CONCLUSION
heading("Conclusion")
para("We built a federated traffic-sign testbed, a set of sticker and generator backdoors ranging from simple to "
     "adaptive and dynamic, and the RootGuard defense. RootGuard is the most consistent of the defenses we tested "
     "against sticker backdoors and generic model poisoning. It is strongest on the dangerous STOP→50 km/h case and "
     "the universal sticker, it holds with up to 40% malicious clients without knowing their number, and it costs no "
     "clean accuracy. It is not a complete answer. The dynamic trigger, the defense-aware attacker and short-lived "
     "spikes still get through. The second-half work has explained the dynamic trigger (its position, not its varying "
     "content), produced a trigger search that finds the real STOP→50 backdoor without false alarms on a clean run, and "
     "fixed most of the damage that poor-quality honest clients do to root-set trust. Turning those partial fixes into a "
     "defense that also stops moving triggers is the remaining work.")

# ====================================================================== REFERENCES
heading("References")
refs = [
    "H. B. McMahan, E. Moore, D. Ramage, S. Hampson and B. A. y Arcas, \"Communication-efficient learning of deep networks "
    "from decentralized data,\" in Proc. AISTATS, 2017, pp. 1273-1282.",
    "Z. Lian, Q. Zeng, W. Wang, D. Xu, W. Meng and C. Su, \"Traffic sign recognition using optimized federated learning in "
    "Internet of Vehicles,\" IEEE Internet of Things Journal, vol. 11, no. 4, pp. 6722-6729, 2024.",
    "P. Raj P V and A. Gupta, \"Assessing the impact of dynamic backdoor attacks on federated learning models,\" in Proc. "
    "Int. Conf. Computational Intelligence and Network Systems (CINS), 2024.",
    "A. Gupta, T. Luo, M. V. Ngo and S. K. Das, \"Long-short history of gradients is all you need: Detecting malicious and "
    "unreliable clients in federated learning,\" in Proc. ESORICS, 2022.",
    "M. González, R. Guerraoui, R. Pinot, G. Rizk, J. Stephan and F. Taïani, \"ByzFL: Research framework for robust "
    "federated learning,\" arXiv:2505.24802, 2025.",
    "X. Fang and M. Ye, \"Towards robust parameter-efficient fine-tuning for federated learning,\" in Advances in Neural "
    "Information Processing Systems (NeurIPS), 2025.",
    "X. Cao, M. Fang, J. Liu and N. Z. Gong, \"FLTrust: Byzantine-robust federated learning via trust bootstrapping,\" in "
    "Proc. NDSS, 2021.",
    "D. Yin, Y. Chen, K. Ramchandran and P. Bartlett, \"Byzantine-robust distributed learning: Towards optimal statistical "
    "rates,\" in Proc. ICML, 2018.",
    "P. Blanchard, E. M. El Mhamdi, R. Guerraoui and J. Stainer, \"Machine learning with adversaries: Byzantine tolerant "
    "gradient descent,\" in Advances in Neural Information Processing Systems (NeurIPS), 2017.",
    "Y. Allouah, S. Farhadkhani, R. Guerraoui, N. Gupta, R. Pinot and J. Stephan, \"Fixing by mixing: A recipe for optimal "
    "Byzantine ML under heterogeneity,\" in Proc. AISTATS, 2023.",
    "E. Bagdasaryan, A. Veit, Y. Hua, D. Estrin and V. Shmatikov, \"How to backdoor federated learning,\" in Proc. "
    "AISTATS, 2020.",
    "G. Baruch, M. Baruch and Y. Goldberg, \"A little is enough: Circumventing defenses for distributed learning,\" in "
    "Advances in Neural Information Processing Systems (NeurIPS), 2019.",
    "J. Stallkamp, M. Schlipsing, J. Salmen and C. Igel, \"Man vs. computer: Benchmarking machine learning algorithms for "
    "traffic sign recognition,\" Neural Networks, vol. 32, pp. 323-332, 2012.",
    "K. Eykholt, I. Evtimov, E. Fernandes, B. Li, A. Rahmati, C. Xiao, A. Prakash, T. Kohno and D. Song, \"Robust "
    "physical-world attacks on deep learning visual classification,\" in Proc. IEEE CVPR, 2018.",
    "C. Xie, K. Huang, P.-Y. Chen and B. Li, \"DBA: Distributed backdoor attacks against federated learning,\" in Proc. "
    "ICLR, 2020.",
    "H. Zhang, J. Jia, J. Chen, L. Lin and D. Wu, \"A3FL: Adversarially adaptive backdoor attacks to federated learning,\" "
    "in Advances in Neural Information Processing Systems (NeurIPS), 2023.",
    "B. Wang, Y. Yao, S. Shan, H. Li, B. Viswanath, H. Zheng and B. Y. Zhao, \"Neural Cleanse: Identifying and mitigating "
    "backdoor attacks in neural networks,\" in Proc. IEEE Symposium on Security and Privacy, 2019.",
]
for i, ref in enumerate(refs, 1):
    q = para(f"[{i}]\t{ref}", align=WD_ALIGN_PARAGRAPH.LEFT, size=9.5, after=2)
    q.paragraph_format.left_indent = Cm(0.9)
    q.paragraph_format.first_line_indent = Cm(-0.9)
    q.paragraph_format.tab_stops.add_tab_stop(Cm(0.9))

out = root / "RootGuard_Project_Report.docx"
doc.save(out)
print("wrote", out, "| v3 reporting runs done:", done)
