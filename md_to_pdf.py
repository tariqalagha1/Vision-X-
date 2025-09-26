import sys
import os
import re
from typing import List

from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    ListFlowable,
    ListItem,
    HRFlowable,
    PageBreak,
)

TITLE_DEFAULT = "Vision-X — Business White Paper"

def build_styles():
    styles = getSampleStyleSheet()
    styles.add(ParagraphStyle(name="TitleX", parent=styles["Title"], fontSize=22, leading=26, spaceAfter=10, alignment=TA_CENTER))
    styles.add(ParagraphStyle(name="H1", parent=styles["Heading1"], fontSize=18, leading=22, spaceBefore=12, spaceAfter=6))
    styles.add(ParagraphStyle(name="H2", parent=styles["Heading2"], fontSize=15, leading=19, spaceBefore=10, spaceAfter=5))
    styles.add(ParagraphStyle(name="H3", parent=styles["Heading3"], fontSize=13, leading=17, spaceBefore=8, spaceAfter=4))
    styles.add(ParagraphStyle(name="BodyX", parent=styles["BodyText"], fontSize=10.5, leading=14))
    styles.add(ParagraphStyle(name="Emphasis", parent=styles["BodyText"], fontSize=10.5, leading=14, textColor=colors.HexColor("#0b5fff")))
    styles.add(ParagraphStyle(name="Code", parent=styles["BodyText"], fontName="Courier", fontSize=9.5, leading=12, backColor=colors.whitesmoke, leftIndent=6, rightIndent=6, spaceBefore=4, spaceAfter=4))
    styles.add(ParagraphStyle(name="Bullet", parent=styles["BodyText"], fontSize=10.5, leading=14, leftIndent=14))
    styles.add(ParagraphStyle(name="Footer", parent=styles["BodyText"], fontSize=8.5, leading=11, alignment=TA_CENTER, textColor=colors.gray))
    return styles

def md_inline_format(text: str) -> str:
    # Basic inline markdown to reportlab’s simple HTML subset
    # Bold **text**
    text = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", text)
    # Italic *text*
    text = re.sub(r"(?<!\*)\*(?!\*)(.+?)(?<!\*)\*(?!\*)", r"<i>\1</i>", text)
    # Inline code `code`
    text = re.sub(r"`([^`]+)`", r"<font face='Courier'>\1</font>", text)
    return text

def flush_paragraph(buf: List[str], story: List, styles):
    if not buf:
        return
    para = md_inline_format(" ".join(buf).strip())
    if para:
        story.append(Paragraph(para, styles["BodyX"]))
        story.append(Spacer(1, 4))
    buf.clear()

def flush_list(list_buf: List[str], story: List, styles, ordered=False):
    if not list_buf:
        return
    items = []
    for li in list_buf:
        li_para = Paragraph(md_inline_format(li.strip()), styles["Bullet"])
        items.append(ListItem(li_para, leftIndent=10))
    story.append(ListFlowable(items, bulletType="1" if ordered else "bullet", start="1"))
    story.append(Spacer(1, 4))
    list_buf.clear()

def header_footer(canvas, doc, title_text: str):
    canvas.saveState()
    # Header line
    canvas.setStrokeColor(colors.lightgrey)
    canvas.setLineWidth(0.4)
    canvas.line(doc.leftMargin, doc.height + doc.topMargin + 2, doc.width + doc.leftMargin, doc.height + doc.topMargin + 2)
    # Header title
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(colors.gray)
    canvas.drawString(doc.leftMargin, doc.height + doc.topMargin + 6, title_text)
    # Footer line
    canvas.setStrokeColor(colors.lightgrey)
    canvas.line(doc.leftMargin, doc.bottomMargin - 6, doc.width + doc.leftMargin, doc.bottomMargin - 6)
    # Page number
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(colors.gray)
    page_txt = f"Page {doc.page}"
    canvas.drawRightString(doc.width + doc.leftMargin, doc.bottomMargin - 18, page_txt)
    canvas.restoreState()

def parse_markdown(md: str, styles, title_text: str) -> List:
    story: List = []
    # Title (first line if starts with "Vision-X — Business White Paper" keep as is)
    # Otherwise, inject a title
    lines = md.splitlines()
    consumed_title = False
    if lines and lines[0].strip().lower().startswith("vision-x — business white paper".lower()):
        story.append(Paragraph(lines[0].strip(), styles["TitleX"]))
        story.append(Spacer(1, 6))
        consumed_title = True
        # remove first line
        lines = lines[1:]
    else:
        story.append(Paragraph(title_text or TITLE_DEFAULT, styles["TitleX"]))
        story.append(Spacer(1, 6))

    para_buf: List[str] = []
    bullet_buf: List[str] = []
    num_buf: List[str] = []
    in_code = False

    for raw in lines:
        line = raw.rstrip("\n")

        # Code block fences
        if line.strip().startswith("```"):
            if not in_code:
                # flush running buffers
                flush_paragraph(para_buf, story, styles)
                flush_list(bullet_buf, story, styles, ordered=False)
                flush_list(num_buf, story, styles, ordered=True)
                in_code = True
                code_lines = []
            else:
                # end code block
                code_text = "\n".join(code_lines)
                # escape HTML entities
                code_text = code_text.replace("&", "&").replace("<", "<").replace(">", ">")
                story.append(Paragraph(f"<font face='Courier'>{code_text}</font>", styles["Code"]))
                story.append(Spacer(1, 4))
                in_code = False
            continue

        if in_code:
            code_lines.append(line)
            continue

        # Headings
        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            flush_paragraph(para_buf, story, styles)
            flush_list(bullet_buf, story, styles, ordered=False)
            flush_list(num_buf, story, styles, ordered=True)
            level = len(m.group(1))
            content = m.group(2).strip()
            if level == 1:
                story.append(Spacer(1, 4))
                story.append(Paragraph(md_inline_format(content), styles["H1"]))
                story.append(HRFlowable(width="100%", thickness=0.5, color=colors.lightgrey, spaceBefore=2, spaceAfter=4))
            elif level == 2:
                story.append(Spacer(1, 4))
                story.append(Paragraph(md_inline_format(content), styles["H2"]))
            else:
                story.append(Paragraph(md_inline_format(content), styles["H3"]))
            continue

        # Lists
        if re.match(r"^\s*[-\*\u2022]\s+.+", line):
            # bullet item
            if num_buf:
                flush_list(num_buf, story, styles, ordered=True)
            bullet_text = re.sub(r"^\s*[-\*\u2022]\s+", "", line).strip()
            bullet_buf.append(bullet_text)
            continue

        if re.match(r"^\s*\d+\.\s+.+", line):
            # ordered list
            if bullet_buf:
                flush_list(bullet_buf, story, styles, ordered=False)
            num_text = re.sub(r"^\s*\d+\.\s+", "", line).strip()
            num_buf.append(num_text)
            continue

        # Horizontal rule
        if re.match(r"^\s*[-]{3,}\s*$", line):
            flush_paragraph(para_buf, story, styles)
            flush_list(bullet_buf, story, styles, ordered=False)
            flush_list(num_buf, story, styles, ordered=True)
            story.append(HRFlowable(width="100%", thickness=0.6, color=colors.lightgrey, spaceBefore=4, spaceAfter=4))
            continue

        # Blank line => flush
        if line.strip() == "":
            flush_list(bullet_buf, story, styles, ordered=False)
            flush_list(num_buf, story, styles, ordered=True)
            flush_paragraph(para_buf, story, styles)
            continue

        # Regular text
        para_buf.append(line.strip())

    # final flush
    flush_list(bullet_buf, story, styles, ordered=False)
    flush_list(num_buf, story, styles, ordered=True)
    flush_paragraph(para_buf, story, styles)

    # Footer contact block detection: if document ends with "Contact" section, emphasize
    # (No special handling needed; already in content.)
    return story

def convert(md_path: str, pdf_path: str, title_text: str):
    styles = build_styles()
    with open(md_path, "r", encoding="utf-8") as f:
        md = f.read()

    story = parse_markdown(md, styles, title_text)

    # Build PDF
    doc = SimpleDocTemplate(
        pdf_path,
        pagesize=A4,
        leftMargin=18*mm,
        rightMargin=18*mm,
        topMargin=20*mm,
        bottomMargin=18*mm,
        title=title_text or TITLE_DEFAULT,
        author="Vision-X",
        subject="Business White Paper",
    )

    def _hf(canvas, doc_obj):
        header_footer(canvas, doc_obj, title_text or TITLE_DEFAULT)

    doc.build(story, onFirstPage=_hf, onLaterPages=_hf)

def main():
    if len(sys.argv) < 3:
        print("Usage: python md_to_pdf.py <input.md> <output.pdf> [title]", file=sys.stderr)
        sys.exit(1)
    md_path = sys.argv[1]
    pdf_path = sys.argv[2]
    title_text = sys.argv[3] if len(sys.argv) > 3 else TITLE_DEFAULT

    if not os.path.exists(md_path):
        print(f"Input file not found: {md_path}", file=sys.stderr)
        sys.exit(2)

    out_dir = os.path.dirname(os.path.abspath(pdf_path)) or "."
    os.makedirs(out_dir, exist_ok=True)

    convert(md_path, pdf_path, title_text)
    print(f"PDF generated: {pdf_path}")

if __name__ == "__main__":
    main()
