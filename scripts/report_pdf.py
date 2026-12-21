"""Create paginated, searchable PDF editions of the published reports, including offline."""

from functools import lru_cache
from html import escape
from io import BytesIO
from pathlib import Path
import shutil
import subprocess
import tempfile
from urllib.parse import urljoin

from bs4 import BeautifulSoup
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from report_language import CHINESE


WIDTH = A4[0] - 108
INK = "#163735"
GREEN = "#0a675b"
SUBTLE = "#49645d"
EDGE = "#cee0d4"
PALE = "#ecf4ee"


@lru_cache
def fonts():
    base = Path("/usr/share/fonts/truetype")
    for name, filename in (
        ("D1Sans", "dejavu/DejaVuSans.ttf"),
        ("D1Bold", "dejavu/DejaVuSans-Bold.ttf"),
        ("D1Han", "wqy/wqy-microhei.ttc"),
    ):
        pdfmetrics.registerFont(TTFont(name, str(base / filename)))


def paragraph_style(name, face, size, leading, color=INK, **settings):
    return ParagraphStyle(name, fontName=face, fontSize=size, leading=leading,
                          textColor=HexColor(color), alignment=TA_LEFT, **settings)


def styles(zh):
    normal, bold = ("D1Han", "D1Han") if zh else ("D1Sans", "D1Bold")
    wrap = {"wordWrap": "CJK"} if zh else {}
    return {
        "title": paragraph_style("Title", bold, 22, 29, spaceAfter=9, **wrap),
        "lead": paragraph_style("Lead", normal, 11, 17, SUBTLE, spaceAfter=10, **wrap),
        "heading": paragraph_style("Section", bold, 15, 21, GREEN, spaceBefore=10,
                                   spaceAfter=6, keepWithNext=True, **wrap),
        "sub": paragraph_style("Sub", bold, 11, 16, INK, spaceBefore=5, spaceAfter=4,
                               keepWithNext=True, **wrap),
        "body": paragraph_style("Body", normal, 10, 15.5, spaceAfter=7, allowWidows=False, **wrap),
        "small": paragraph_style("Caption", normal, 8.5, 12.5, SUBTLE, spaceAfter=6, **wrap),
        "note": paragraph_style("Note", normal, 10, 15, GREEN, backColor=HexColor(PALE),
                                borderPadding=6, spaceBefore=6, spaceAfter=10, leftIndent=6,
                                rightIndent=6, **wrap),
        "th": paragraph_style("Column", bold, 8.5, 11, GREEN, **wrap),
        "td": paragraph_style("Cell", normal, 8.5, 11, **wrap),
    }


def clean(node):
    """Preserve punctuation and intra-word spacing when a sentence contains inline markup."""
    return " ".join(node.get_text().split())


def equation(string):
    """Linear notation for the eight displayed equations in the Stair 1 articles."""
    replacements = {
        r"\tau_{\rm req}": "τ(req)", r"\boldsymbol{\tau}": "τ", r"\mathbf r": "r",
        r"\mathrm{base}": "base", r"\mathrm{s}": "s", r"\ddot q": "q″", r"\dot q": "q′",
        r"\qquad": "     ", r"\tau": "τ", r"\times": " × ", r"\omega": "ω", r"\zeta": "ζ",
        r"\lVert": "‖", r"\rVert": "‖", r"\ge": " ≥ ", r"\,": " ", r"\ ": " ",
        r"^\star": "*", "^2": "²", r"\!": "", r"\left": "", r"\right": "",
        r"\max": "max", r"\min": "min", "_{base}": "(base)",
    }
    for old, new in replacements.items():
        string = string.replace(old, new)
    return string


def table_flow(table, style):
    cells = [[Paragraph(escape(clean(cell)), style[cell.name]) for cell in row.find_all(["th", "td"])]
             for row in table.find_all("tr")]
    if not cells:
        return []
    columns = max(map(len, cells))
    if not columns:
        return []
    weight = [max([len(row[i].getPlainText()) for row in cells if len(row) > i] + [1]) for i in range(columns)]
    weight = [min(10, max(3.3, value ** .5)) for value in weight]
    grid = Table(cells, colWidths=[WIDTH * w / sum(weight) for w in weight], repeatRows=1,
                 hAlign="LEFT", spaceBefore=2, spaceAfter=10)
    grid.setStyle(TableStyle([
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("BACKGROUND", (0, 0), (-1, 0), HexColor("#dceee4")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [HexColor("#f5faf7"), HexColor("#ffffff")]),
        ("LINEBELOW", (0, 0), (-1, -1), .45, HexColor(EDGE)),
        ("TOPPADDING", (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return [grid]


def svg_to_png(svg):
    """Rasterize both inline plots and repository diagrams for the PDF."""
    converter = shutil.which("rsvg-convert")
    if converter:
        return subprocess.run(
            [converter, "--format=png", "--width=1220", "--keep-aspect-ratio"],
            input=svg, stdout=subprocess.PIPE, check=True, timeout=20,
        ).stdout

    # Older local preview setups only installed the desktop thumbnailer.
    thumbnailer = shutil.which("gdk-pixbuf-thumbnailer")
    if thumbnailer:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "figure.svg"
            path.write_bytes(svg)
            png = Path(directory) / "figure.png"
            subprocess.run([thumbnailer, "-s", "1220", path, png], check=True, timeout=20)
            return png.read_bytes()
    raise RuntimeError("PDF diagrams require rsvg-convert. On Ubuntu run 'sudo apt-get install librsvg2-bin'.")


def picture(data, width=WIDTH):
    image = Image(BytesIO(data))
    ratio = min(width / image.imageWidth, 174 / image.imageHeight)
    image.drawWidth, image.drawHeight = image.imageWidth * ratio, image.imageHeight * ratio
    image.hAlign = "CENTER"
    return [Spacer(1, 3), image, Spacer(1, 6)]


def diagram(svg):
    """Reuse the data coordinates of the inline plot with print-safe colours."""
    drawing = f"""<svg xmlns="http://www.w3.org/2000/svg" width="360" height="202" viewBox="0 0 360 202">
    <style>text{{font:14px sans-serif}} .ring{{fill:none;stroke:#12685d}}
    polyline{{stroke:#12685d;fill:none;stroke-width:2.5}} .gold{{stroke:#b27237}}</style>
    <rect x="0" y="0" width="360" height="202" fill="#eff6f1" rx="12"/>
    <g fill="#12685d">{svg.decode_contents()}</g></svg>"""
    return picture(svg_to_png(drawing.encode("utf-8")))


def report_content(page, path, root, output, zh, online):
    """Export the reading text, including closed disclosures, independent of live widget state."""
    soup = BeautifulSoup(page, "html.parser")
    article = soup.select_one(".report-card")
    for node in article.select('[lang="en"]' if zh else '[lang="zh-CN"]'):
        node.decompose()
    for node in article.select("script, style, button, .filters, .inspect, .rangebox, .switch, select"):
        node.decompose()

    style = styles(zh)
    result = []

    def add(value, kind="body"):
        if value:
            result.append(Paragraph(escape(value), style[kind]))

    def inline(node):
        if not node.name:
            return escape(str(node))
        if node.name == "a" and node.has_attr("href"):
            url = urljoin(online, node["href"])
            if url.startswith(("https://", "http://")):
                return f'<link href="{escape(url, quote=True)}" color="{GREEN}"><u>{escape(clean(node))}</u></link>'
        return "".join(inline(child) for child in node.children)

    def media_picture(node, width=WIDTH):
        name = node.get("poster" if node.name == "video" else "src")
        if name and not name.startswith(("http:", "https:", "data:")):
            source = (path.parent / name).resolve()
            if source.is_relative_to(output.resolve()) and source.is_file():
                # The SVGs in the site use browser CSS variables. The repository editions
                # have fixed colours and work in a standalone PDF rasterizer.
                if source.suffix == ".svg":
                    data = svg_to_png((root / "assets" / source.name).read_bytes())
                else:
                    data = source.read_bytes()
                return picture(data, width)
        return []

    def media(node):
        result.extend(media_picture(node))
        if node.name == "video" and not node.parent.find("figcaption"):
            add(node.get("data-zh" if zh else "data-en") or node.get("aria-label"), "small")

    def replay_pair(node):
        # A single row keeps both poses and their linked captions together across page breaks.
        columns = []
        for figure in node.select("figure"):
            contents = media_picture(figure.video, WIDTH / 2 - 12)
            if figure.svg:
                # The HTML parser lowercases SVG attribute names. Restore the viewBox for XML.
                drawing = str(figure.svg).replace("viewbox=", "viewBox=")
                contents.extend(picture(svg_to_png(drawing.encode("utf-8")), WIDTH / 2 - 12))
                values = "   /   ".join(clean(span) for span in figure.select(".clearance-readings span"))
                contents.append(Paragraph(escape(values), style["small"]))
            contents.append(Paragraph(inline(figure.figcaption), style["small"]))
            columns.append(contents)
        pair = Table([columns], colWidths=[WIDTH / 2] * 2, spaceAfter=6)
        pair.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
        result.append(pair)

    def visit(node):
        tag = node.name
        classes = node.get("class", [])
        if tag in {"script", "style", "button", "input", "label", "select", "output", "svg", "canvas"}:
            return
        if tag == "table":
            result.extend(table_flow(node, style))
        elif "replay-pair" in classes:
            replay_pair(node)
        elif "actions" in classes:
            links = [inline(link) for link in node.select("a[href]") if link.get_text(strip=True)]
            if links:
                result.append(Paragraph("   ·   ".join(links), style["small"]))
        elif tag in {"img", "video"}:
            media(node)
        elif tag == "p" and node.find("img"):
            media(node.img)
        elif tag == "h2":
            number = node.find_previous_sibling("span", class_="no")
            title = f"{clean(number)}  {clean(node)}" if number else clean(node)
            add(title, "heading")
        elif tag in {"h3", "h4", "summary"}:
            add(" · ".join(node.stripped_strings) if tag == "summary" else clean(node), "sub")
        elif tag in {"p", "figcaption", "li", "blockquote"}:
            kind = "small" if tag == "figcaption" or "note" in classes else "body"
            marker = "•  " if tag == "li" else ""
            if tag == "li" and node.parent.name == "ol":
                marker = f'{1 + len(node.find_previous_siblings("li"))}.  '
            content = marker + inline(node)
            if content.strip():
                result.append(Paragraph(content, style[kind]))
        elif "kbox" in classes:
            for formula in node.select("[data-tex]"):
                add(equation(formula["data-tex"]), "note")
        elif "flow" in classes:
            # The HTML numbers the steps with a CSS counter, which is absent from the PDF.
            for number, step in enumerate(node.find_all("div", recursive=False), 1):
                label = clean(step.b.extract()) if step.b else ""
                add(f"{number:02}  {label}  ·  {clean(step)}", "note")
        elif "callout" in classes:
            add("  ".join(node.stripped_strings), "note")
        elif "source" in classes or "cmp-ref" in classes:
            add(" · ".join(node.stripped_strings), "small")
        elif tag == "a" and "blocklink" in classes:
            url = escape(urljoin(online, node["href"]), quote=True)
            text = escape(clean(node.b) if node.b else clean(node))
            result.append(Paragraph(f'<link href="{url}" color="{GREEN}">{text}</link>', style["sub"]))
            for p in node.find_all("p"):
                add(clean(p))
        elif tag == "a" and node.get("href", "").startswith("https://"):
            url = escape(node["href"], quote=True)
            result.append(Paragraph(f'<link href="{url}" color="{GREEN}">{escape(clean(node))}</link>',
                                    style["small"]))
        else:
            for child in node.find_all(recursive=False):
                visit(child)

    lead = article.select_one(".lead")
    add(clean(lead.h1), "title")
    if lead.p:
        label = lead.p.select_one("strong:first-child")
        if label:
            add(clean(label.extract()), "sub")
        add(clean(lead.p), "lead")
    if lead.img:
        media(lead.img)
    elif lead.svg:
        result.extend(diagram(lead.svg))
    scores = article.select(".scores > div")
    if scores:
        highlights = "   /   ".join("  ".join(item.stripped_strings) for item in scores)
        add(highlights, "note")
    for section in article.select("main > section"):
        visit(section)
    return result


def export_pdf(destination, page, html_path, language, site, day, title, root):
    fonts()
    zh = language == CHINESE
    destination.parent.mkdir(parents=True, exist_ok=True)
    site_title = site["title"][language]
    online = urljoin(site["pages_url"], html_path.relative_to(destination.parent.parent).as_posix())
    content = report_content(page, html_path, root, destination.parent.parent, zh, online)

    def footer(canvas, doc):
        canvas.saveState()
        canvas.setStrokeColor(HexColor(EDGE))
        canvas.line(48, A4[1] - 46, A4[0] - 48, A4[1] - 46)
        canvas.line(48, 45, A4[0] - 48, 45)
        canvas.setFillColor(HexColor(GREEN))
        canvas.setFont("D1Han" if zh else "D1Bold", 9)
        canvas.drawString(48, A4[1] - 35, site_title)
        caption = ("会议" if zh else "Meetings") if day == "meetings" else day
        canvas.drawRightString(A4[0] - 48, A4[1] - 35, caption)
        canvas.setFont("D1Han" if zh else "D1Sans", 8)
        canvas.drawString(48, 29, title)
        canvas.drawRightString(A4[0] - 79, 29, "在线阅读 ↗" if zh else "View online ↗")
        canvas.linkURL(online, (A4[0] - 150, 24, A4[0] - 75, 40))
        canvas.drawRightString(A4[0] - 48, 29, str(doc.page))
        canvas.restoreState()

    document = SimpleDocTemplate(str(destination), pagesize=A4, title=title, author=site_title,
                                 leftMargin=48, rightMargin=48, topMargin=55, bottomMargin=56,
                                 invariant=True, pageCompression=True)
    document.build(content, onFirstPage=footer, onLaterPages=footer)
