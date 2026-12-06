"""CSV, Excel (.xlsx via openpyxl), and PDF (via reportlab) export generators."""
import csv
import io
from datetime import datetime, timezone

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def to_csv_bytes(headers: list[str], rows: list[list]) -> bytes:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(headers)
    writer.writerows(rows)
    return buf.getvalue().encode("utf-8-sig")


def to_excel_bytes(title: str, subtitle: str, headers: list[str], rows: list[list]) -> bytes:
    wb = Workbook()
    ws = wb.active
    ws.title = "Anarish IoT Export"

    ws["A1"] = f"Anarish IoT — Amber Group AC R&D Platform | {title}"
    ws["A1"].font = Font(name="Calibri", size=14, bold=True, color="0F1E36")
    ws["A2"] = subtitle
    ws["A2"].font = Font(name="Calibri", size=10, italic=True, color="475569")

    header_row = 4
    header_fill = PatternFill(start_color="0F1E36", end_color="0F1E36", fill_type="solid")
    header_font = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    alt_fill = PatternFill(start_color="F1F5F9", end_color="F1F5F9", fill_type="solid")

    for col_idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=header_row, column=col_idx, value=h)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for r_idx, row in enumerate(rows, start=header_row + 1):
        for c_idx, val in enumerate(row, start=1):
            cell = ws.cell(row=r_idx, column=c_idx, value=val)
            cell.font = Font(name="Calibri", size=10, color="1E293B")
            if r_idx % 2 == 1:
                cell.fill = alt_fill

    for col in ws.columns:
        max_len = 10
        col_letter = col[0].column_letter
        for cell in col:
            if cell.row >= header_row and cell.value is not None:
                max_len = max(max_len, min(42, len(str(cell.value)) + 3))
        ws.column_dimensions[col_letter].width = max_len

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def to_pdf_bytes(title: str, subtitle: str, headers: list[str], rows: list[list], summary_lines: list[str] | None = None) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(A4),
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=14 * mm,
        bottomMargin=14 * mm,
    )
    styles = getSampleStyleSheet()
    elements = []

    title_style = styles["Heading1"]
    title_style.textColor = colors.HexColor("#0F1E36")
    title_style.fontSize = 15
    elements.append(Paragraph(f"Anarish IoT — Amber Group R&D | {title}", title_style))

    sub_style = styles["Normal"]
    sub_style.textColor = colors.HexColor("#475569")
    sub_style.fontSize = 9.5
    gen_ts = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    elements.append(Paragraph(f"{subtitle}  |  Generated: {gen_ts}  |  DEMO DATA", sub_style))
    elements.append(Spacer(1, 6 * mm))

    if summary_lines:
        for line in summary_lines:
            elements.append(Paragraph(f"• {line}", sub_style))
        elements.append(Spacer(1, 4 * mm))

    # Truncate columns cleanly if very wide
    max_cols = min(len(headers), 9)
    tbl_data = [headers[:max_cols]] + [[str(c)[:34] for c in r[:max_cols]] for r in rows[:60]]
    col_w = (265 * mm) / max(1, max_cols)
    tbl = Table(tbl_data, colWidths=[col_w] * max_cols, repeatRows=1)
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F1E36")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 8.5),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(tbl)
    doc.build(elements)
    return buf.getvalue()
