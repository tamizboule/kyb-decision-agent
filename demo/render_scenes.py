"""Render demo video scenes as 1920x1080 PNGs.

Used to produce demo/kyb-demo.mp4. Needs Pillow, PNG exports of
docs/architecture.svg and docs/dataset.svg saved next to them as
docs/architecture.png and docs/dataset.png (not committed, the SVGs
are the source), and captured terminal output in
demo/scenes/baseline.txt. Output lands in demo/scenes/.
"""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "demo" / "scenes"
W, H = 1920, 1080
BG = (18, 24, 32)
FG = (236, 240, 244)
ACCENT = (110, 200, 160)
MUTED = (160, 172, 184)
TERM_BG = (10, 14, 18)
TERM_FG = (190, 230, 200)

FONT_CANDIDATES = {
    "sans": ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
             "/System/Library/Fonts/Helvetica.ttc"],
    "sans_bold": ["/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                  "/System/Library/Fonts/Helvetica.ttc"],
    "mono": ["/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf",
             "/System/Library/Fonts/Menlo.ttc"],
}


def pick_font(kind):
    for candidate in FONT_CANDIDATES[kind]:
        if Path(candidate).exists():
            return candidate
    raise FileNotFoundError("no font found for " + kind)


SANS = pick_font("sans")
SANS_B = pick_font("sans_bold")
MONO = pick_font("mono")


def font(path, size):
    return ImageFont.truetype(path, size)


def canvas(title, subtitle=None):
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((90, 60), title, font=font(SANS_B, 58), fill=FG)
    if subtitle:
        d.text((90, 140), subtitle, font=font(SANS, 34), fill=MUTED)
    return img, d


def save(img, name):
    OUT.mkdir(parents=True, exist_ok=True)
    img.save(OUT / name)
    print("wrote", name)


def scene_title():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    d.text((W // 2, 380), "KYB decision agent", font=font(SANS_B, 96),
           fill=FG, anchor="mm")
    d.text((W // 2, 500),
           "Rules first. LLM for the ambiguous remainder.",
           font=font(SANS, 44), fill=ACCENT, anchor="mm")
    d.text((W // 2, 570),
           "A human validates anything risky.",
           font=font(SANS, 44), fill=ACCENT, anchor="mm")
    d.text((W // 2, 720),
           "Synthetic data. Every claim measured on a labelled set.",
           font=font(SANS, 34), fill=MUTED, anchor="mm")
    save(img, "scene1_title.png")


def scene_image(name, title, subtitle, image_path):
    img, _ = canvas(title, subtitle)
    pic = Image.open(image_path).convert("RGB")
    max_w, max_h = W - 180, H - 300
    pic.thumbnail((max_w, max_h))
    x = (W - pic.width) // 2
    y = 230 + (max_h - pic.height) // 2
    img.paste(pic, (x, y))
    save(img, name)


def scene_terminal(name, title, subtitle, command, output_text):
    img, d = canvas(title, subtitle)
    d.rounded_rectangle([90, 230, W - 90, H - 80], radius=18,
                        fill=TERM_BG, outline=(60, 72, 84), width=2)
    y = 270
    d.text((130, y), "$ " + command, font=font(MONO, 32),
           fill=(240, 220, 150))
    y += 60
    for line in output_text.strip().splitlines():
        d.text((130, y), line, font=font(MONO, 30), fill=TERM_FG)
        y += 44
    save(img, name)


def scene_scorecard():
    img, d = canvas("Rules plus agent, measured live",
                    "claude-sonnet-5-5, 19 agent calls, holdout split")
    rows = [
        ("Rules only", "99 / 100", "human queue 31"),
        ("Agent, first run", "94 / 100",
         "over-approved name-only sanctions"),
        ("Agent + guardrail", "98 / 100",
         "human queue 30, no false Reject"),
    ]
    y = 320
    for label, score, note in rows:
        d.text((140, y), label, font=font(SANS_B, 44), fill=FG)
        d.text((760, y), score, font=font(SANS_B, 52), fill=ACCENT)
        d.text((1080, y + 8), note, font=font(SANS, 34), fill=MUTED)
        y += 130
    d.text((140, y + 30),
           "Fix was policy in code, not a better prompt:",
           font=font(SANS, 38), fill=FG)
    d.text((140, y + 95),
           "sanctions hits always go to a human.",
           font=font(SANS_B, 42), fill=ACCENT)
    d.text((140, y + 185),
           "Latency about 2.5s, cost about $0.007 per agent case.",
           font=font(SANS, 34), fill=MUTED)
    save(img, "scene5_scorecard.png")


def scene_queue():
    img, d = canvas("Human review queue",
                    "Streamlit over the audit log, overrides append")
    stats = [("Waiting on a human", "31"), ("Human review", "19"),
             ("Document chase", "12")]
    x = 140
    for label, value in stats:
        d.text((x, 300), label, font=font(SANS, 32), fill=MUTED)
        d.text((x, 350), value, font=font(SANS_B, 90), fill=FG)
        x += 560
    lines = [
        "KYB-0049  human_review  NAME_ONLY_SANCTIONS_MATCH",
        "Blue Trading GmbH, CH, IMPORT_EXPORT, 148000 EUR/month",
        "Director: Felix Simon, born 1984-02-10, IE",
        "",
        "Audit history",
        "#97 rules, Review via rules, route ambiguous",
        "#98 final, Review via rules, route human_review",
        "",
        "Your decision:  Approve   Reject   Request documents",
    ]
    y = 540
    for line in lines:
        d.text((140, y), line, font=font(MONO, 34), fill=TERM_FG)
        y += 52
    save(img, "scene6_queue.png")


def scene_close():
    img = Image.new("RGB", (W, H), BG)
    d = ImageDraw.Draw(img)
    lines = [
        ("Rules first.", FG),
        ("LLM for the ambiguous remainder.", FG),
        ("A human validates anything risky.", FG),
        ("", FG),
        ("Every claim measured before it is believed.", ACCENT),
    ]
    y = 330
    for text, color in lines:
        if text:
            d.text((W // 2, y), text, font=font(SANS_B, 56),
                   fill=color, anchor="mm")
        y += 95
    save(img, "scene7_close.png")


def main():
    scene_title()
    scene_image("scene2_architecture.png", "Design and flow",
                "Every box on this diagram is built",
                REPO / "docs" / "architecture.png")
    scene_image("scene3_dataset.png", "Synthetic labelled dataset",
                "100 cases, dev 70, holdout 30, one mutation per edge case",
                REPO / "docs" / "dataset.png")
    baseline = (OUT / "baseline.txt").read_text()
    scene_terminal("scene4_baseline.png", "Rules baseline",
                   "Deterministic scorer, cited evidence, no labels read",
                   "python3 evals/rules_baseline.py", baseline)
    scene_scorecard()
    scene_queue()
    scene_close()


if __name__ == "__main__":
    main()
