"""Mid-semester report (single column) -> Midsem_Report_RootGuard.docx. Equations are written as native Word (OMML)
equations; scripts/finish_midsem.ps1 exports the PDF.
Table numbers are read from the result logs, not typed in.  python scripts/build_midsem.py"""
import json
import re
import statistics as st
from pathlib import Path

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt, Cm, RGBColor

root = Path(__file__).resolve().parents[1]
FONT = "Times New Roman"


def cell_stats(d, name, seeds):
    v = []
    for s in seeds:
        H = json.load(open(root / d / f"{name}_s{s}.json"))["hist"]
        v.append(st.mean(h["asr"] for h in H[-10:]) * 100)
    return st.mean(v), (st.pstdev(v) if len(v) > 1 else 0)


doc = Document()
sec = doc.sections[0]
sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
for side in ("left_margin", "right_margin"):
    setattr(sec, side, Cm(2.1))
sec.top_margin, sec.bottom_margin = Cm(2.0), Cm(2.0)

base = doc.styles["Normal"]
base.font.name, base.font.size = FONT, Pt(11)
base.element.rPr.rFonts.set(qn("w:eastAsia"), FONT)
base.paragraph_format.space_after = Pt(5)
base.paragraph_format.line_spacing = 1.0

# page numbers in the footer
fp = sec.footer.paragraphs[0]
fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
for kind, txt in (("begin", None), (None, "PAGE"), ("end", None)):
    r = fp.add_run()
    if kind:
        e = OxmlElement("w:fldChar"); e.set(qn("w:fldCharType"), kind); r._r.append(e)
    else:
        e = OxmlElement("w:instrText"); e.set(qn("xml:space"), "preserve"); e.text = txt; r._r.append(e)
    r.font.size = Pt(9)


def para(text, align=WD_ALIGN_PARAGRAPH.JUSTIFY, size=None, italic=False, bold=False, after=None, before=None, indent=None):
    """Plain paragraph; **bold** and *italic* spans are honoured."""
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
        r = p.add_run(tok.strip("*"))
        r.bold = bold or tok.startswith("**")
        r.italic = italic or (tok.startswith("*") and not tok.startswith("**"))
        if size:
            r.font.size = Pt(size)
    return p


def heading(text, level=1):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(10 if level == 1 else 6)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    r = p.add_run(text)
    r.bold = True
    r.italic = level == 2
    r.font.size = Pt(12.5 if level == 1 else 11)
    return p


# --- tiny OMML (Word equation) builders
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

L_ = delim(r("l"))
dl = ssubsup(r("Δ"), r("i"), L_)          # Δ_i^(l)
gl = ssubsup(r("g"), r("0"), L_)          # g_0^(l)
EQS = {
    1: ssubsup(tilde(r("Δ")), r("i"), L_) + r("=") + frac(delim(gl, "‖", "‖"), delim(dl, "‖", "‖")) + r(" ") + dl,
    2: ssub(r("t"), r("i")) + r("=") + func("max", delim(r("0, ") + frac(r("1"), r("L")) +
            nsum(r("l=1"), r("L"), func("cos", delim(dl + r(", ") + gl))))),
    3: ssub(r("Δ"), r("global", True)) + r("=") + frac(nsum(r("i"), "", ssub(r("t"), r("i")) + ssub(tilde(r("Δ")), r("i"))),
                                                         nsum(r("i"), "", ssub(r("t"), r("i")))),
}


def equation(n):
    """Display equation centred in a borderless 3-cell table with its number on the right."""
    from docx.oxml import parse_xml
    t = doc.add_table(rows=1, cols=3)
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for j, w in enumerate((1.8, 12.8, 1.8)):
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


def shade(cell, hex_fill):
    tcPr = cell._tc.get_or_add_tcPr()
    s = OxmlElement("w:shd"); s.set(qn("w:val"), "clear"); s.set(qn("w:color"), "auto"); s.set(qn("w:fill"), hex_fill)
    tcPr.append(s)


def band(mu):
    """Traffic-light cell colour for an attack success rate: green < 10%, amber 10-50%, red > 50%."""
    return "C6EFCE" if mu < 10 else ("FFEB9C" if mu <= 50 else "FFC7CE")


def table(header, rows, widths, bold_min=True, caption=None, key=True):
    if caption:
        c = para(caption, align=WD_ALIGN_PARAGRAPH.CENTER, size=10, after=3, before=6)
        c.paragraph_format.keep_with_next = True
    t = doc.add_table(rows=1 + len(rows), cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    for j, h in enumerate(header):
        cl = t.rows[0].cells[j]
        cl.text = ""
        r = cl.paragraphs[0].add_run(h); r.bold = True; r.font.size = Pt(10)
        cl.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.CENTER if j else WD_ALIGN_PARAGRAPH.LEFT
        shade(cl, "D9E2F3")
    for i, row in enumerate(rows, 1):
        nums = [x[0] for x in row[1:] if isinstance(x, tuple)]
        best = min(nums) if nums and bold_min else None
        for j, x in enumerate(row):
            cl = t.rows[i].cells[j]
            cl.text = ""
            p = cl.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            if isinstance(x, tuple):  # (mean, std): big mean, small grey spread, coloured cell
                mu, sd = x
                r = p.add_run(f"{mu:.0f}%")
                r.bold = round(mu) == round(best)
                r.font.size = Pt(10.5)
                s = p.add_run(f"  ±{sd:.0f}")
                s.font.size, s.font.color.rgb = Pt(7.5), RGBColor(0x6B, 0x6B, 0x6B)
                p.alignment = WD_ALIGN_PARAGRAPH.CENTER
                shade(cl, band(round(mu)))
            else:
                r = p.add_run(x)
                r.font.size = Pt(10)
                r.bold = j == len(row) - 1 and j > 0 and len(header) > 5  # verdict column
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j == 0 else WD_ALIGN_PARAGRAPH.CENTER
    for i, row in enumerate(t.rows):
        for j, w in enumerate(widths):
            row.cells[j].width = Cm(w)
            row.cells[j].vertical_alignment = 1
            row.cells[j].paragraphs[0].paragraph_format.keep_with_next = True  # keep table and key on one page
    if not key:
        para("Same colour key as Table 1.", align=WD_ALIGN_PARAGRAPH.CENTER, size=8.5, italic=True, before=2, after=6)
        return t
    para("Cell colour: green = under 10% attack success, amber = 10-50%, red = over 50%. Bold = lowest in the row. "
             "Small grey number = spread (standard deviation) across runs.", align=WD_ALIGN_PARAGRAPH.CENTER, size=8.5,
             italic=True, before=2, after=6)
    return t


# ---------------------------------------------------------------- title block
para("Robust Federated Learning for Traffic-Sign Recognition under Dynamic Backdoor Attacks",
     align=WD_ALIGN_PARAGRAPH.CENTER, size=16, bold=True, after=4)
para("Mid-Semester Progress Report", align=WD_ALIGN_PARAGRAPH.CENTER, size=12, italic=True, after=6)
para("Ishan Rajesh (2023A7PS0074U)     Purab Rihal (2023A7PS0095U)", align=WD_ALIGN_PARAGRAPH.CENTER, size=11, after=0)
para("BITS Pilani, Dubai Campus", align=WD_ALIGN_PARAGRAPH.CENTER, size=11, after=12)

p = para("**Abstract.** Federated learning (FL) lets a fleet of vehicles train a shared traffic-sign classifier without "
         "uploading their camera images, but the server never sees how each client trained, so a handful of dishonest "
         "clients can plant a backdoor in the shared model. In our setting the backdoor is a small sticker: a 50 km/h sign "
         "carrying the sticker is read as STOP, or a stickered STOP sign is read as 50 km/h. This report covers the work done "
         "in the first half of the semester. We built an FL testbed on the GTSRB dataset with 20 clients holding uneven "
         "(non-IID) data, a family of sticker backdoors whose size, position, rotation and lighting change every time the "
         "sticker is applied, adaptive variants that try to look like honest updates, and a generator-based dynamic trigger. "
         "We also designed RootGuard, a server-side defense that compares every client update, one layer at a time, with a "
         "reference update the server computes on a small clean dataset, and that then briefly retrains the global model to "
         "ignore stickers. With 30% of clients malicious, RootGuard cuts the success of the STOP-to-50 km/h attack from 83% "
         "to 8% and keeps working with 40% malicious clients. It does not stop the dynamic trigger (74% success), and a "
         "defense-aware attacker gets past it more often than past a plain trimmed mean. Both gaps are the focus of the "
         "second half of the project.", size=10.5)
p.paragraph_format.left_indent = p.paragraph_format.right_indent = Cm(0.8)
p.paragraph_format.space_after = Pt(8)

# ---------------------------------------------------------------- 1
heading("1. Introduction")
para("Recognising traffic signs is one of the basic perception jobs of a self-driving or driver-assist car. A good "
     "classifier needs images from many roads, cameras and weather conditions, and the cars that collect those images "
     "belong to different owners and manufacturers. Sending all of that raw footage to one server is costly and a privacy risk."
     " Federated learning [1] sidesteps the problem: each vehicle trains the current model on its "
     "own images and sends back only the change to the weights, and the server averages these changes into a new global "
     "model. Lian et al. [2] applied this idea to traffic-sign recognition in an Internet-of-Vehicles setting and reached "
     "97.1% accuracy on GTSRB, close to the 97.4% of centralised training.")
para("The catch is that the server has to accept updates it cannot check. A client that controls its own training data "
     "can teach the model a hidden rule, a backdoor, which only fires when a particular trigger appears in the input [11]. "
     "On clean images the model behaves normally, so watching the overall accuracy reveals nothing. For a traffic-sign "
     "model the consequences are physical. Eykholt et al. [14] showed that a few stickers on a real stop sign were enough "
     "to fool an image classifier. In FL the attacker has an easier job: it does not have to search for a sticker that "
     "fools a fixed model, because it can train the model to react to a sticker of its own choosing. Raj P V and Gupta [3] "
     "pushed this further with dynamic triggers, which change from one input to the next, and found that FedAvg, median, "
     "trimmed mean and FoolsGold failed to stop it on MNIST and CIFAR-10.")
para("We chose this topic because it falls in the space between the papers we started from. Lian et al. [2] bring FL to "
     "traffic signs but do not consider attackers at all, while [3], [4] and [5] study attacks and defenses on generic "
     "image benchmarks. We wanted to find out whether a defense still holds when the trigger is something a person could "
     "actually stick on a road sign, when that trigger looks different in every photo, and when the attacker shapes its "
     "update to avoid the defense. GTSRB [13] has no 40 km/h class, so our main target pair is 50 km/h and STOP. A "
     "stickered 50 km/h sign read as STOP causes sudden phantom braking; the reverse, a STOP sign read as 50 km/h, means "
     "the car drives through a junction, which is the more dangerous of the two.")

# ---------------------------------------------------------------- 2
heading("2. Literature Review and Research Gaps")
para("**Robust Aggregation Rules.** The oldest line of defense replaces the plain average with a statistic that ignores "
     "extreme values: the coordinate-wise median and trimmed mean [8], or Krum and Multi-Krum [9], which keep the updates "
     "closest to their neighbours. ByzFL [5] collects these rules in one library, together with pre-processing steps such "
     "as nearest-neighbour mixing (NNM) [10] and standard attacks such as sign flipping and ALIE [12]. These rules need a "
     "rough count of attackers and assume honest updates resemble each other, which stops being true when every client "
     "sees a different mix of signs. They were also built for attackers who want to wreck the model; a backdoor update "
     "changes very little and can sit comfortably inside the honest spread.")
para("**History-Based Client Detection.** MUD-HoG [4] keeps a short-term and a long-term history of each client's "
     "updates and uses them to tell malicious clients apart from unreliable ones, meaning honest clients whose images are "
     "blurry or low resolution. It is evaluated on sign-flipping, additive-noise and label-flipping attacks rather than "
     "trigger backdoors, and a client that only attacks now and then can keep its long-term history looking clean.")
para("**Root-Dataset Trust Bootstrapping.** FLTrust [7] gives the server a small clean \"root\" dataset. Each round the server "
     "trains on it, and every client is weighted by the cosine similarity between its update and the server's, after "
     "its update is rescaled to the size of the server's. The whole model is treated as one long vector. RFedLR [6] "
     "deals with label noise rather than attackers, when large pre-trained models are fine-tuned with LoRA, but its "
     "habit of treating noise-sensitive parameters separately from the rest pushed us to look at a model layer by layer "
     "instead of as a single vector.")
para("From these papers we see three gaps. First, none of them puts federated traffic-sign recognition together with "
     "backdoor attacks. Second, the triggers studied in [3]-[5] are digital patterns on digit or object benchmarks, not "
     "triggers that vary the way a sticker does when photographed from different distances and in different light. "
     "Third, defenses are mostly tested against attackers that ignore them, so we know little about how they behave when "
     "the attacker adapts.")

# ---------------------------------------------------------------- 3
heading("3. Proposed Approach and Contributions")
para("Our attacks model a physical sticker on the sign itself. Each time a sticker is applied it gets a new size, position "
     "on the sign, rotation or mirror image, brightness, sensor noise and overall lighting, so the network never sees the "
     "same trigger pixels twice and the backdoor has to survive camera-like variation. The attacks are also "
     "source-specific: attackers add stickered signs of other classes with their correct labels (cover samples), so only "
     "the chosen sign flips, which is harder to notice.")
para("**Attack Types.** We built eight attack scenarios, ordered roughly from the simplest attacker to the most "
     "adaptive one:", after=2)
for item in ["**Basic sticker backdoor (50→STOP and STOP→50).** Attackers label stickered source-class signs with the "
             "target class and add cover samples. The first direction causes phantom braking; the second makes the car "
             "drive through a stop sign.",
             "**Universal sticker.** A sticker on a sign of any class makes it read as STOP. No cover samples are used, so "
             "the attack is broader but also easier to notice.",
             "**Size-matched sticker.** The attacker rescales each layer of its update to twice the typical honest size, "
             "so filters that look at update size see nothing unusual. This is an optimistic case for the attacker, "
             "since it is allowed to see the honest updates.",
             "**Defense-aware sticker.** The attacker blends its poisoned update with its own clean update, using the "
             "largest share of poison that keeps the cosine similarity to the clean update at 0.6 or more, and copies the "
             "clean update's layer sizes. It needs no knowledge of the other clients.",
             "**Unseen sticker design.** A magenta cross, a shape outside the family of stickers the defender trains "
             "with, combined with the defense-aware strategy.",
             "**On/off attacker.** Joins at round 15 and attacks only in alternating 10-round windows, so that its update "
             "history looks clean to history-based detectors such as MUD-HoG [4].",
             "**Dynamic (generator) trigger.** A fixed generator network produces a different 6×6 patch, with different "
             "content and corner position, for every image, in the spirit of the dynamic attacks in [3].",
             "**Generic attacks.** Sign flipping, ALIE [12] and label flipping, which damage the model as a whole "
             "instead of planting a trigger."]:
    q = para("•  " + item, indent=0.6, after=1)
    q.paragraph_format.first_line_indent = Cm(-0.4)
para("On the defense side, RootGuard extends the FLTrust idea in two ways. It measures trust and rescales updates "
     "separately for each layer instead of over the whole model, and after every round it fine-tunes the global model on "
     "stickered root images that keep their true labels, which teaches the model that a sticker should not change its "
     "answer. Every number is a mean over three seeds, and we report the cases where "
     "our defense loses.")

# ---------------------------------------------------------------- 4
heading("4. Experimental Methodology")
para("**Dataset and Model Configuration.** We use GTSRB [13] (43 classes, resized to 32×32 colour images), loaded from a Hugging Face "
     "mirror because the official host could not be reached; the mirror has 26,640 training and 12,630 test images. A "
     "stratified 2% of the training split (533 images, at least three per class) is held by the server as its root set "
     "and removed from client data. The training data is split across 20 clients with a Dirichlet distribution "
     "(α = 0.5), which gives each client a lopsided mix of sign classes. In each of 40 rounds the server samples 10 "
     "clients, and each trains a small CNN (three convolutional layers, two fully connected layers) for two epochs with "
     "SGD (learning rate 0.03, momentum 0.9, batch 128). Six of the 20 clients (30%) are malicious, so about three of "
     "the ten sampled each round are attackers.")
para("**Threat Model and Attack Scenarios.** Malicious clients add stickered copies of their source-class images labelled with the target class, "
     "plus cover samples, and train for four epochs instead of two. The sticker is a small coloured grid of 4-7 pixels "
     "on a 32-pixel image, pasted digitally onto the GTSRB crops; we have not yet photographed real stickers. The "
     "scenarios themselves are listed in Section 3.")
para("**Evaluation Metric.** The attack success rate (ASR) is the share of stickered test images of the source class that the "
     "global model assigns to the target class, using fresh random stickers. We average it over the last 10 rounds of "
     "each run and then report the mean ± standard deviation over seeds 0, 1 and 2.")

# ---------------------------------------------------------------- 5
heading("5. Proposed Defense: RootGuard")
para("Each round, the server first trains the current global model on its root set for the same number of SGD steps "
     "as a typical client, which gives a reference update g₀. The model is split into L = 5 layer groups (three "
     "convolutional, two fully connected). For client update Δᵢ and layer group l, RootGuard first rescales the client's "
     "change in that layer to the size of the server's change in the same layer:")
equation(1)
para("This removes any advantage from sending a larger update. FLTrust [7] does the same for the model as a whole, but "
     "a single overall norm still lets an attacker push most of its change into one layer while the total looks normal. "
     "Next, every client receives a trust score:", after=3)
equation(2)
para("Averaging the cosine over layers, rather than computing one cosine over the whole vector, matters in this model "
     "because the first fully connected layer holds about 83% of all weights and would otherwise decide the score on its "
     "own. Updates pointing away from the reference get zero trust. The new global update is the trust-weighted average "
     "of the rescaled updates; if every client gets zero trust, the server falls back to g₀:", after=3)
equation(3)
para("The last step, which we call immunisation, runs after aggregation. The server takes five small SGD steps "
     "(learning rate 0.003) on batches of 64 root images, in which 30% of the images carry a random 2×2 or 3×3 coloured "
     "sticker but keep their true label. This counters the rule the attackers are trying to teach (\"sticker means "
     "change the label\") without knowing which sticker they use.")
para("When we logged the trust scores, attackers in the 50→STOP "
     "attack received an average trust of 0.18 against 0.26 for honest clients, and only 12% of attacker updates were "
     "given zero trust. RootGuard therefore limits the attackers more than it detects them: the per-layer rescaling stops "
     "them from outweighing everyone else, trust trims their share a little, and immunisation removes part of what "
     "gets through. Only sign flipping was cut out completely (100% of attacker updates at zero "
     "trust).")

# ---------------------------------------------------------------- 6
heading("6. Preliminary Results and Discussion")
para("Table 1 compares the attack success rate under no defense (FedAvg), trimmed mean with NNM (from ByzFL [5], given "
     "the true number of attackers each round, which favours it), FLTrust [7] and RootGuard. Each cell is the share of "
     "stickered signs the final model gets wrong in the attacker's favour, so lower is better. The last column gives "
     "our reading of each row; a tie means the gap between the best two is smaller than the run-to-run spread.", after=3)
M = "results/v2_main"
rows = []
for label, sc, verdict in [("50 km/h → STOP", "sl_stop", "Tie (within spread)"),
                           ("STOP → 50 km/h", "stop_sl", "RootGuard"),
                           ("Universal sticker", "sl_stop_univ", "RootGuard"),
                           ("Size-matched", "sl_stop_nm", "Tie (within spread)"),
                           ("Defense-aware", "sl_stop_aware", "Trimmed mean"),
                           ("Unseen sticker design", "cross_aware", "Tie (within spread)"),
                           ("Dynamic trigger", "dyn_stop_nm", "None hold up")]:
    rows.append([label] + [cell_stats(M, f"{d}_{sc}", [0, 1, 2]) for d in ("fedavg", "trmean", "fltrust", "rootguard")]
                + [verdict])
table(["Attack", "No defense", "Trimmed mean", "FLTrust", "RootGuard", "Best defense"], rows,
      [3.7, 2.2, 2.5, 2.2, 2.4, 3.7],
      caption="Table 1. Attack success rate with 30% malicious clients (mean of 3 runs, last 10 of 40 rounds).")
para("Without a defense every attack works: 97% of stickered 50 km/h signs are read as STOP, and clean accuracy does "
     "not drop (85-91% under attack against 84% with no attacker), so watching accuracy alone would not reveal it."
     " RootGuard is clearly ahead on the safety-critical STOP→50 attack (8% against 40% for trimmed "
     "mean) and on the universal sticker (31% against 93% and 99%), although 31% is still too high. On 50→STOP and the "
     "size-matched attack the defenses are within each other's error bars, so we do not claim a win there.")
para("The adaptive rows go against us. The defense-aware attacker gets through RootGuard 16% of the time, against 2% for "
     "trimmed mean, with a large spread because one seed leaks much more than the others; the unseen sticker design is "
     "closer (5% against 2%). Both attackers stay close to "
     "a clean update in direction and size, so they also look similar to RootGuard's reference. (The on/off attacker is "
     "not in the table: it was too weak to measure, reaching only 2% even with no defense.) The dynamic trigger beats "
     "every defense: RootGuard allows 74%, and even the best result (trimmed mean, 44 ± 35%) is very unstable. The "
     "generator places its patch in an image corner, outside the region where our immunisation stickers go, and an early "
     "attempt to also place immunisation stickers on the border did not help.")
para("RootGuard does not cost accuracy. With no attacker it reaches 85 ± 1% clean accuracy, against 84% for FedAvg and "
     "82% for trimmed mean and FLTrust. It also handles the generic attacks best: under sign flipping it keeps 85% "
     "accuracy, while FedAvg falls to 66%, trimmed mean to 48% and Multi-Krum collapses to 5%; under ALIE it keeps 82% "
     "against 76% for the others. In a two-seed ablation, the per-layer trust provided most of the protection and "
     "immunisation added about three points of clean accuracy.")
para("Table 2 varies the share of malicious clients on the 50→STOP attack. Here trimmed mean is given a fixed trim "
     "count of 2, as a deployment would choose in advance, and RootGuard needs no such setting.", after=3)
S = "results/v2_sweep"
rows = []
for mf in ("0.1", "0.2", "0.3", "0.4", "0.5"):
    rows.append([f"{int(float(mf) * 100)}%"] + [cell_stats(S, f"{d}_sl_stop_mf{mf}", [0, 1]) for d in ("trmean", "fltrust", "rootguard")])
table(["Malicious clients", "Trimmed mean (trim = 2)", "FLTrust", "RootGuard"], rows, [3.2, 4.6, 3.0, 3.0], key=False,
      caption="Table 2. Attack success rate on 50 km/h → STOP as the share of malicious clients grows (mean of 2 runs).")
para("Trimmed mean falls apart once attackers exceed what its trim count covers (71% success at 40%), while RootGuard "
     "stays below 10% up to 40% malicious clients and breaks at 50% (77%), which is expected once attackers are close to "
     "a majority. These are end-of-training averages, but "
     "in single rounds where several attackers happen to be sampled together, RootGuard's ASR spikes to "
     "58% on 50→STOP and 90% on STOP→50 before recovering. A model released at the wrong round would carry the backdoor.")

# ---------------------------------------------------------------- 7
heading("7. Limitations and Future Work")
para("The current results come from a simulation: 32×32 GTSRB crops, a small CNN, 40 rounds and digitally pasted "
     "stickers. RootGuard also assumes the server owns a small clean labelled dataset, which a real fleet operator could "
     "collect but which is not free. We have no separate validation split, so tuning decisions on our development seed "
     "looked at test-set numbers, and some optimism toward our settings is possible. The work planned for the rest of the "
     "semester follows directly from these gaps:")
for item in ["**Dynamic-Trigger Mitigation.** Find out why the generator trigger survives (patch location, input dependence or "
             "both) and test immunisation with triggers drawn from a wider family, including generated ones.",
             "**Adaptive Attack Evaluation.** Build an attacker that optimises against RootGuard's own reference update and "
             "immunisation step, rather than the heuristic defense-aware attacker used so far.",
             "**Per-Round Model Validation.** Test each new global model against stickered root images before releasing it, to "
             "catch the transient spikes described in Section 6.",
             "**Unreliable-Client Handling.** Add honest clients with blurry or low-resolution images, as studied in MUD-HoG [4], "
             "and check that RootGuard does not punish them as if they were attackers.",
             "**Physical-World Validation.** Photograph printed stickers on real or printed signs to check whether the backdoor, "
             "and the defense, carry over from digital composites."]:
    q = para("•  " + item, indent=0.6, after=2)
    q.paragraph_format.first_line_indent = Cm(-0.4)

heading("8. Conclusion")
para("In the first half of the semester we built a federated traffic-sign testbed, a set of sticker backdoors that "
     "range from simple to adaptive and dynamic, and the RootGuard defense. RootGuard is the most consistent of the "
     "defenses we tested against sticker backdoors and generic attacks, especially for the dangerous STOP→50 km/h case "
     "and when up to 40% of clients are malicious, and it does so without losing clean accuracy. It is not a complete "
     "answer: the dynamic trigger and the defense-aware attacker still get through, and short-lived spikes remain. "
     "Closing those gaps is the goal for the second half.")

# ---------------------------------------------------------------- refs
heading("References")
refs = [
    "H. B. McMahan, E. Moore, D. Ramage, S. Hampson and B. A. y Arcas, \"Communication-efficient learning of deep networks "
    "from decentralized data,\" in Proc. AISTATS, 2017, pp. 1273-1282.",
    "Z. Lian, Q. Zeng, W. Wang, D. Xu, W. Meng and C. Su, \"Traffic sign recognition using optimized federated learning in "
    "Internet of Vehicles,\" IEEE Internet of Things Journal, vol. 11, no. 4, pp. 6722-6729, 2024, doi: 10.1109/JIOT.2023.3312348.",
    "P. Raj P V and A. Gupta, \"Assessing the impact of dynamic backdoor attacks on federated learning models,\" in Proc. "
    "Int. Conf. Computational Intelligence and Network Systems (CINS), 2024, doi: 10.1109/CINS63881.2024.10864408.",
    "A. Gupta, T. Luo, M. V. Ngo and S. K. Das, \"Long-short history of gradients is all you need: Detecting malicious and "
    "unreliable clients in federated learning,\" in Proc. ESORICS, 2022 (arXiv:2208.10273).",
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
]
for i, r in enumerate(refs, 1):
    q = para(f"[{i}]\t{r}", align=WD_ALIGN_PARAGRAPH.LEFT, size=9.5, after=1)
    q.paragraph_format.left_indent = Cm(0.9)
    q.paragraph_format.first_line_indent = Cm(-0.9)
    q.paragraph_format.tab_stops.add_tab_stop(Cm(0.9))

out = root / "Midsem_Report_RootGuard.docx"
doc.save(out)
print("wrote", out)
