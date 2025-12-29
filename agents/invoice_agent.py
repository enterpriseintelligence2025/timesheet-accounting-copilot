from typing import List, Tuple
import pandas as pd
import io
import random
from datetime import datetime
from docx import Document
from docx.shared import Pt, Inches
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml.shared import OxmlElement, qn

import math
import uuid
from datetime import datetime
from decimal import Decimal

from num2words import num2words
from reportlab.lib import pagesizes
from reportlab.lib.pagesizes import A4
from reportlab.lib.units import inch, cm, mm
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.enums import TA_LEFT, TA_CENTER, TA_RIGHT
from reportlab.lib.colors import black, HexColor, Color
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Image,
    Table,
    TableStyle,
    PageBreak,
    Frame,
    KeepTogether,
)
from reportlab.lib import colors
from reportlab.pdfgen import canvas
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# ------------------------------
# Utilities & helpers
# ------------------------------

def _set_table_borders(table):
    """Apply single-line black borders to an entire table."""
    tbl = table._element
    tblBorders = (
        '<w:tblBorders xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:top w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
        '<w:left w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
        '<w:bottom w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
        '<w:right w:val="single" w:sz="12" w:space="0" w:color="000000"/>'
        '<w:insideH w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
        '<w:insideV w:val="single" w:sz="6" w:space="0" w:color="000000"/>'
        '</w:tblBorders>'
    )
    from docx.oxml import parse_xml
    tbl.tblPr.append(parse_xml(tblBorders))


def _b(p, text):
    run = p.add_run(text)
    run.bold = True
    return run


def _fmt_money(x: float) -> str:
    try:
        return f"{x:,.2f}"
    except Exception:
        return str(x)


def _rupees_to_words(n: float) -> str:
    """Very small, dependency-free converter for integers to words in Indian system.
    Handles up to crores. For paise, we append "and XX Paisa". Good enough as a placeholder.
    """
    units = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
             "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen", "Eighteen", "Nineteen"]
    tens = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]

    def two(num):
        if num == 0:
            return ""
        if num < 20:
            return units[num]
        return tens[num // 10] + (" " + units[num % 10] if num % 10 != 0 else "")

    def three(num):
        hundred = num // 100
        rest = num % 100
        if hundred and rest:
            return units[hundred] + " Hundred " + two(rest)
        if not hundred and rest:
            return two(rest)
        if hundred and not rest:
            return units[hundred] + " Hundred"
        return ""

    integer = int(round(n))
    paise = int(round((n - int(n)) * 100))

    crore = integer // 10000000
    integer %= 10000000
    lakh = integer // 100000
    integer %= 100000
    thousand = integer // 1000
    integer %= 1000
    hundred = integer

    result = ""
    if crore:
        result += three(crore) + " Crore "
    if lakh:
        result += three(lakh) + " Lakh "
    if thousand:
        result += three(thousand) + " Thousand "
    if hundred:
        result += three(hundred)

    result = result.strip()
    if not result:
        result = "Zero"

    if paise:
        return f"{result} And {two(paise)} Paisa"
    return result + " Only"


def _kv(cell, k: str, v: str):
    p = cell.paragraphs[0]
    p.clear()
    _b(p, f"{k} : ")
    p.add_run(str(v))


# ------------------------------
# Core: build the invoice DOCX exactly like the Excel visual
# ------------------------------

def _invoice_docx(annexure: bool, client: str, project: str, billing_period: str, group_df: pd.DataFrame) -> bytes:
    doc = Document()

    # Base style
    styles = doc.styles['Normal']
    styles.font.name = 'Calibri'
    styles.font.size = Pt(10.5)

        # ------------------ HEADER WITH LOGO ------------------
    header_tbl = doc.add_table(rows=1, cols=3)  # 3 columns: Logo | Title | Copy Type
    header_tbl.autofit = True
    _set_table_borders(header_tbl)

    cell_logo, cell_title, cell_copy = header_tbl.rows[0].cells

    # --- LEFT: Add company logo ---
    paragraph_logo = cell_logo.paragraphs[0]
    run_logo = paragraph_logo.add_run()
    run_logo.add_picture("assets/selona-logo.jpg", width=Inches(1.0))  # adjust size
    paragraph_logo.alignment = WD_ALIGN_PARAGRAPH.LEFT

    # --- CENTER: TAX INVOICE ---
    p_center = cell_title.paragraphs[0]
    p_center.alignment = WD_ALIGN_PARAGRAPH.CENTER
    _b(p_center, "TAX INVOICE")

    # --- RIGHT: ORIGINAL FOR RECIPIENT ---
    p_right = cell_copy.paragraphs[0]
    p_right.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    _b(p_right, "ORIGINAL FOR RECIPIENT")

    doc.add_paragraph("")

    # ------------------ ADDRESS BLOCKS: Dispatch vs Invoice To ------------------
    addr_tbl = doc.add_table(rows=1, cols=2)
    _set_table_borders(addr_tbl)
    l, r = addr_tbl.rows[0].cells

    # Dispatch address (Left)
    p = l.paragraphs[0]
    _b(p, "Invoice Dispatch address")
    _b(l.add_paragraph("Name  : ABC Limited"), "")
    _b(l.add_paragraph("Address : "), "")
    l.add_paragraph("ABC Colony,  ABC Square")
    l.add_paragraph("Estate Mathura Road Bengaluru-560295")

    # Invoice To (Right)
    p = r.paragraphs[0]
    _b(p, "Invoice To:")
    _b(l.add_paragraph(f"Name  : {client or 'ABC Limited'}"), "")
    _b(r.add_paragraph("Address : "), "")
    r.add_paragraph("ABC Colony,  ABC Square")
    r.add_paragraph("Estate Mathura Road Bengaluru-560295")
    r.add_paragraph("")

    rt = r.add_table(rows=6, cols=2)
    rt.allow_autofit = True
    _set_table_borders(rt)
    rt.cell(0,0).text = "State"
    rt.cell(0,1).text = "Delhi"
    rt.cell(1,0).text = "Place of Supply"
    rt.cell(1,1).text = "Delhi"
    rt.cell(2,0).text = "State Code"
    rt.cell(2,1).text = "07"
    rt.cell(3,0).text = "Country"
    rt.cell(3,1).text = "India"
    rt.cell(4,0).text = "GSTTIN/Unique ID"
    rt.cell(4,1).text = "07ABCDE3210B1YE"
    rt.cell(5,0).text = "Tax Applicable"
    rt.cell(5,1).text = "Yes"
    # for i in range(6):
    #     rt.cell(i,1).text = ""  # keep second column blank for visual spacing

    doc.add_paragraph("")

    # ------------------ DETAILS GRID (left/right columns) ------------------
    details_tbl = doc.add_table(rows=4, cols=4)
    _set_table_borders(details_tbl)

    # Row 0
    details_tbl.cell(0,0).text = "Client ID"
    details_tbl.cell(0,1).text = "CDFDL"

    details_tbl.cell(0,2).text = "HSN/SAC"
    details_tbl.cell(0,3).text = "998734"

    rnd = random.randint(1000, 9999)
    inv_no = f"TD{datetime.now().strftime('%y')}T{datetime.now().strftime('%m%d')}-{rnd}"

    details_tbl.cell(1,0).text = "Invoice No."
    details_tbl.cell(1,1).text = inv_no

    details_tbl.cell(1,2).text = "Invoice Date"
    details_tbl.cell(1,3).text = datetime.now().strftime('%d-%b-%y')

    details_tbl.cell(2,0).text = "Service Month"
    details_tbl.cell(2,1).text = billing_period or "2025-26"

    details_tbl.cell(2,2).text = "Payment Term"
    details_tbl.cell(2,3).text = "NET 45"

    details_tbl.cell(3,0).text = "Vendor Code"
    details_tbl.cell(3,1).text = "16659"

    details_tbl.cell(3,2).text = "Description of service"
    details_tbl.cell(3,3).text = "Installation services of radio, television and communications"


    doc.add_paragraph("")

    # ------------------ ITEMS TABLE ------------------
    cols = ["Sr No", "Name of the Associate", "E-Code", "Qty.", "Rate", "AMOUNT (Rs.)"]
    items = doc.add_table(rows=1, cols=len(cols))
    _set_table_borders(items)

    for i, c in enumerate(cols):
        items.rows[0].cells[i].text = c

    g = group_df.copy()
    # expected incoming fields: task/name -> associate name, ecode, hours -> qty, hourly_rate -> rate
    # use placeholders if missing
    if "hours" not in g:
        g["hours"] = 1.0
    if "hourly_rate" not in g:
        g["hourly_rate"] = 75000.0
    if "employee_name" not in g and "employee" in g:
        g["employee_name"] = g["employee"]
    if "employee_name" not in g:
        g["employee_name"] = ["Jatin Asawa", "Shilpa Dupam"][: len(g)]
    if "ecode" not in g:
        g["ecode"] = [f"T{12356+i}" for i in range(len(g))]

    g["line_total"] = g["hours"].astype(float) * g["hourly_rate"].astype(float)

    for idx, r in g.reset_index(drop=True).iterrows():
        row = items.add_row().cells
        row[0].text = str(idx + 1)
        row[1].text = str(r.get("employee_name", ""))
        row[2].text = str(r.get("ecode", ""))
        row[3].text = f"{float(r.get('hours', 1.0)):.2f}"
        row[4].text = _fmt_money(float(r.get('hourly_rate', 0)))
        row[5].text = _fmt_money(float(r.get('line_total', 0)))

    # SUB TOTAL line (visual row)
    sub_total = float(g["line_total"].sum())
    st = doc.add_table(rows=1, cols=2)
    _set_table_borders(st)
    st.cell(0,0).text = "SUB TOTAL"
    st.cell(0,1).text = _fmt_money(sub_total)

    # ------------------ TAX SPLIT ------------------
    # As per screenshot, IGST @ 18% has value, CGST/SGST show '-'
    # You can later toggle apply_igst to False to compute 9% + 9% instead.
    apply_igst = True  # placeholder to match the uploaded invoice screenshot

    tax_tbl = doc.add_table(rows=3, cols=3)
    _set_table_borders(tax_tbl)

    # Headers invisible, but we keep 3 columns: label, rate, amount
    # CGST
    tax_tbl.cell(0,0).text = "CGST @"
    tax_tbl.cell(0,1).text = "9%"
    tax_tbl.cell(0,2).text = "-" if apply_igst else _fmt_money(sub_total * 0.09)

    # SGST
    tax_tbl.cell(1,0).text = "SGST / UTGST @"
    tax_tbl.cell(1,1).text = "9%"
    tax_tbl.cell(1,2).text = "-" if apply_igst else _fmt_money(sub_total * 0.09)

    # IGST
    igst_amt = sub_total * 0.18 if apply_igst else 0.0
    tax_tbl.cell(2,0).text = "IGST @"
    tax_tbl.cell(2,1).text = "18%"
    tax_tbl.cell(2,2).text = _fmt_money(igst_amt)

    grand_total = sub_total + igst_amt + (0 if apply_igst else (sub_total * 0.18))

    # TOTAL row
    tot = doc.add_table(rows=1, cols=2)
    _set_table_borders(tot)
    tot.cell(0,0).text = "TOTAL"
    tot.cell(0,1).text = _fmt_money(grand_total)

    # RUPEES IN WORDS, RCM, COUNT OF ASSOCIATES
    more_tbl = doc.add_table(rows=3, cols=2)
    _set_table_borders(more_tbl)
    more_tbl.cell(0,0).text = "RUPEES IN WORDS :"
    more_tbl.cell(0,1).text = f"Rupees {_rupees_to_words(grand_total)}"
    more_tbl.cell(1,0).text = "REVERSE CHARGE MECHANISM"
    more_tbl.cell(1,1).text = "NO"
    more_tbl.cell(2,0).text = "COUNT OF ASSOCIATES:"
    more_tbl.cell(2,1).text = "NA"

    doc.add_paragraph("")

    # ------------------ TERMS & CONDITIONS ------------------
    _b(doc.add_paragraph("TERMS & CONDITIONS:"), "")
    doc.add_paragraph("1. All Payments should be made as per the terms specified in the agreement and subject to realization of the same")
    doc.add_paragraph("2. Please quote the Invoice Number/s and exact amount break up details while remitting the payment")
    doc.add_paragraph("3. Kindly make the Payment through RTGS/NEFT, Our Bank wiring details as mentioned Below")

    # ------------------ BANK DETAILS ------------------
    _b(doc.add_paragraph("ABC DIGITAL PRIVATE LIMITED's BANK DETAILS:"), "")

    bank_tbl = doc.add_table(rows=4, cols=4)
    _set_table_borders(bank_tbl)
    bank_tbl.cell(0,0).text = "BANK ACCOUNT NO.:"
    bank_tbl.cell(0,1).text = "123456789123456"
    bank_tbl.cell(0,2).text = "BANK NAME &"
    bank_tbl.cell(0,3).text = "HDFC BANK LTD.,"

    bank_tbl.cell(1,0).text = "RTGS/NEFT CODE:"
    bank_tbl.cell(1,1).text = "HDFC0000421"
    bank_tbl.cell(1,2).text = "ADDRESS:"
    bank_tbl.cell(1,3).text = "No. 8/24 SALCO CENTRE,"

    bank_tbl.cell(2,0).text = "IFSC CODE:"
    bank_tbl.cell(2,1).text = "HDFC0000421"
    bank_tbl.cell(2,2).text = ""
    bank_tbl.cell(2,3).text = "RICHMOND ROAD"

    bank_tbl.cell(3,0).text = "MICR CODE:"
    bank_tbl.cell(3,1).text = "56024321"
    bank_tbl.cell(3,2).text = ""
    bank_tbl.cell(3,3).text = "BANGALORE -560025"

    # Cheque in favour row (separate)
    chq_tbl = doc.add_table(rows=1, cols=2)
    _set_table_borders(chq_tbl)
    chq_tbl.cell(0,0).text = "CHEQUE IN FAVOR OF (PAYABLE AT PAR OR @ METRO LOCATIONS):"
    chq_tbl.cell(0,1).text = "ABC DIGITAL PRIVATE LIMITED"

    # ------------------ STATUTORY DETAILS ------------------
    stat_tbl = doc.add_table(rows=2, cols=4)
    _set_table_borders(stat_tbl)
    stat_tbl.cell(0,0).text = "OUR INCOME TAX PAN:"
    stat_tbl.cell(0,1).text = "AAFCT8257N"
    stat_tbl.cell(0,2).text = "OUR GSTIN:"
    stat_tbl.cell(0,3).text = "29AAFCT8257N1ZG   STATE CODE: 29"

    stat_tbl.cell(1,0).text = "ESI-CODE:"
    stat_tbl.cell(1,1).text = "50000497560001001'"
    stat_tbl.cell(1,2).text = "PF-CODE:"
    stat_tbl.cell(1,3).text = "PYBOM1722641000"

    from_tbl = doc.add_table(rows=1, cols=2)
    _set_table_borders(from_tbl)
    from_tbl.cell(0,0).text = "INVOICE FROM ADDRESS"
    from_tbl.cell(0,1).text = "ABC DIGITAL PRIVATE LIMITED, #77, Ascent Building, Indiranagar Industrial Layout, Jyothi Nivas College Road, Indiranagar, Bangalore - 560 095"

    doc.add_paragraph("")

    # ------------------ FOOTER / SIGNATORY ------------------
    _b(doc.add_paragraph("FOR ABC DIGITAL PRIVATE LIMITED"), "")
    doc.add_paragraph("")
    doc.add_paragraph("")
    doc.add_paragraph("Authorized Signatory")

    p = doc.add_paragraph("Save paper, save trees… Please do not print this invoice unless it is absolutely necessary")
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT

    doc.add_paragraph("**This is a system generated document/Invoice and does not require physical signature. Any unauthorized use, disclosure, dissemination, or copying of this document is strictly prohibited and may be unlawful")

    doc.add_paragraph('For any Invoice related queries please contact Ph: "080-3324 3423" or mail us "digital.acc@ABC.com"')

    # Save buffer
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# ------------------------------
# Public API: generate_invoices (unchanged signature)
# ------------------------------

def generate_invoices(annexure:bool, timesheet_df: pd.DataFrame, billing_period: str) -> List[Tuple[str, bytes]]:
    if timesheet_df.empty:
        return []
    files = []
    for (client, project), g in timesheet_df.groupby(["client", "project"], dropna=False):

        c = str(client or "Unknown").replace(" ", "_")
        p = str(project or "General").replace(" ", "_")
        # docx_bytes = _invoice_docx(annexure or False, client or "Unknown", project or "General", billing_period, g)
        pdf_bytes = create_invoice_pdf(annexure or False, client or "Unknown", project or "General",billing_period, group_df=g)
        # files.append((f"invoice_{c}_{p}.docx", docx_bytes))
        files.append((f"invoice_{c}_{p}.pdf", pdf_bytes))
    return files


def create_invoice_pdf(
    annexure: bool,
    client: str,
    project: str,
    billing_period: str,
    group_df: pd.DataFrame,
    invoice_no: str = None,
    invoice_date: str = None,
    po_number: str = None,
    billed_by: dict = None,
    billed_to: dict = None,
) -> bytes:
    """
    Create invoice PDF bytes.

    - annexure: if True, append timesheet breakdown starting from page 2.
    - client, project, billing_period: textual fields used in header/details.
    - group_df: pandas DataFrame expected to contain fields:
        - employee_name (or employee)
        - ecode (optional)
        - hours (Qty)
        - hourly_rate (Rate)
        - description (optional)
      If missing, the function will synthesize placeholder values.
    - invoice_no / invoice_date / po_number: optional overrides
    - billed_by / billed_to: dicts to override the default 'BILLED BY' and 'BILLED TO' blocks.
    """

    # Defaults
    if not invoice_no:
        invoice_no = f"TD{datetime.now().strftime('%y')}T{datetime.now().strftime('%m%d')}-{str(uuid.uuid4())[:4]}"
    if not invoice_date:
        invoice_date = datetime.now().strftime("%d-%b-%Y")
    if not po_number:
        po_number = "TLE-EIS-XXXX-XXX"

    if billed_by is None:
        billed_by = {
            "name": "ABC DIGITAL PRIVATE LIMITED",
            "address_lines": [
                "#77, Ascent Building, Indiranagar Industrial Layout,",
                "Jyothi Nivas College Road, Indiranagar, Bangalore - 560295",
            ],
            "gstin": "29AAFCT8257N1ZG",
        }

    if billed_to is None:
        billed_to = {
            "name": client or "Client Name",
            "address_lines": [project or "Project / Address line 1"],
            "gstin": "29CLIENTGST0000X",
        }

    # Prepare dataframe
    if isinstance(group_df, pd.DataFrame):
        g = group_df.copy()
    else:
        # if user passes a list or dict, convert to DataFrame
        g = pd.DataFrame(group_df)

    # Fill missing columns with placeholders
    if "employee_name" not in g.columns and "employee" in g.columns:
        g["employee_name"] = g["employee"]
    if "employee_name" not in g.columns:
        g["employee_name"] = [f"Associate {i+1}" for i in range(len(g) or 1)]
    if "ecode" not in g.columns:
        g["ecode"] = [f"T{12345+i}" for i in range(len(g))]
    if "hours" not in g.columns:
        g["hours"] = 0.0
    if "hourly_rate" not in g.columns:
        g["hourly_rate"] = 0.0
    if "description" not in g.columns:
        g["description"] = ""

    # Ensure numeric conversions
    g["hours"] = g["hours"].astype(float)
    g["hourly_rate"] = g["hourly_rate"].astype(float)
    # line total
    g["line_total"] = g["hours"] * g["hourly_rate"]

    # aggregated values for the single line item on main invoice
    total_qty = float(g["hours"].sum())
    # careful: if there are zero rows, avoid mean NaN
    avg_rate = float(g["hourly_rate"].mean()) if len(g) > 0 else 0.0
    sub_total = float(g["line_total"].sum())

    # Tax computation (as per previous sample: CGST 9% + SGST 9%)
    cgst_amt = sub_total * 0.09
    sgst_amt = sub_total * 0.09
    total_tax = cgst_amt + sgst_amt
    total_amount = sub_total + total_tax

    # Build PDF
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=A4,
        topMargin=22 * mm,
        bottomMargin=18 * mm,
        leftMargin=10 * mm,
        rightMargin=18 * mm,
    )

    # Styles
    style_h_center = ParagraphStyle(
        name="CenterBold", fontName="Helvetica-Bold", fontSize=14, alignment=TA_CENTER, leading=16
    )
    style_h_left = ParagraphStyle(
        name="LeftBold", fontName="Helvetica-Bold", fontSize=10, alignment=TA_LEFT, leading=12
    )
    style_normal = ParagraphStyle(
        name="Normal", fontName="Helvetica", fontSize=9.5, leading=12, alignment=TA_LEFT
    )
    style_right = ParagraphStyle(
        name="Right", fontName="Helvetica", fontSize=9.5, alignment=TA_RIGHT, leading=12
    )
    style_small = ParagraphStyle(
        name="Small", fontName="Helvetica", fontSize=8.5, leading=10, alignment=TA_LEFT
    )

    elements = []

    # ------------------------------------------------
    # Header with top-left logo and centered TAX INVOICE title and right-side metadata
    # ------------------------------------------------
    # Left: logo image (if available)
    logo_path = "assets/selona-logo.jpg"
    try:
        logo = Image(logo_path, width=34 * mm, height=12 * mm)
    except Exception:
        # fallback to empty placeholder if logo not found
        logo = Paragraph("", style_normal)

    # Build a three column header: logo | title block | invoice meta
    header_data = [
        [
            logo,
            Paragraph("<b>TAX INVOICE</b>", style_h_center),
            Paragraph(
                # f"<b>Original For Recipient</b><br/><br/>"
                f"<b>Invoice No:</b> {invoice_no}<br/>"
                f"<b>Invoice Date:</b> {invoice_date}<br/>"
                f"<b>Service Month:</b> {billing_period or ''}",
                style_right,
            ),
        ]
    ]
    header_tbl = Table(header_data, colWidths=[40 * mm, 90 * mm, 60 * mm], hAlign="LEFT")
    header_tbl.setStyle(
        TableStyle(
            [
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.append(header_tbl)
    elements.append(Spacer(1, 6))

    # ------------------------------------------------
    # Billed By / Billed To block
    # ------------------------------------------------
    billed_table = [
        [
            Paragraph("<b>Invoice From:</b>", style_h_left),
            Paragraph("<b>Invoice To:</b>", style_h_left),
        ],
        [
            Paragraph(
                f"<b>{billed_by['name']}</b><br/>{'<br/>'.join(billed_by['address_lines'])}<br/>GSTIN: {billed_by.get('gstin','')}",
                style_normal,
            ),
            Paragraph(
                f"<b>{billed_to['name']}</b><br/>{'<br/>'.join(billed_to['address_lines'])}<br/>GSTIN: {billed_to.get('gstin','')}",
                style_normal,
            ),
        ],
    ]
    billed_tbl = Table(billed_table, colWidths=[95 * mm, 95 * mm])
    billed_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP")]))
    elements.append(billed_tbl)
    elements.append(Spacer(1, 10))

    # ------------------------------------------------
    # Single summarized items table (main invoice)
    # ------------------------------------------------
    # "Quantity", "Rate",
    items_header = ["Description", "Quantity", "Rate", "Base Amount"]
    summary_row = [
        "Manpower Charges",
        total_qty,
        _fmt_money(avg_rate),
        _fmt_money(sub_total),
    ]

    table_data = [items_header, summary_row]

    # Add Subtotal and tax rows below
    table_data += [
        ["", "", Paragraph("<b>SUB TOTAL</b>", style_right), Paragraph(f"<b>INR {_fmt_money(sub_total)}</b>", style_right)],
        ["", "", "CGST @ 9%:", f"INR {_fmt_money(cgst_amt)}"],
        ["", "", "SGST @ 9%:", f"INR {_fmt_money(sgst_amt)}"],
        ["", "", Paragraph("<b>TOTAL TAX</b>", style_right), Paragraph(f"<b>INR {_fmt_money(total_tax)}</b>", style_right)],
        ["", "", Paragraph("<b>TOTAL</b>", style_right), Paragraph(f"<b>INR {_fmt_money(total_amount)}</b>", style_right)],
    ]

    col_widths = [100 * mm, 25 * mm, 35 * mm, 35 * mm]
    items_tbl = Table(table_data, colWidths=col_widths, hAlign="LEFT", repeatRows=1)
    items_tbl.setStyle(
        TableStyle(
            [
                ("GRID", (0, 0), (-1, 1), 0.3, colors.black),  # grid for header + summary row
                ("BACKGROUND", (0, 0), (-1, 0), Color(0.95, 0.95, 0.95)),
                ("FONTSIZE", (0, 0), (-1, -1), 10),
                ("LEFTPADDING", (0, 0), (-1, -1), 6),
                ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ("ALIGN", (1, 1), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("SPAN", (0, len(table_data) - 6), (1, len(table_data) - 6)),  # span for SUB TOTAL label area if needed
            ]
        )
    )
    elements.append(items_tbl)
    elements.append(Spacer(1, 12))

    # ------------------------------------------------
    # Amount in words and some other meta info
    # ------------------------------------------------
    amount_words = _rupees_to_words(total_amount)
    more_tbl_data = [
        ["Amount in Words:", Paragraph(f"<b>{amount_words}</b>", style_normal)],
        ["Reverse Charge Mechanism", "NO"],
        # ["Count of Associates", str(len(g))],
    ]
    more_tbl = Table(more_tbl_data, colWidths=[40 * mm, 150 * mm])
    more_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("FONTSIZE", (0, 0), (-1, -1), 9)]))
    elements.append(more_tbl)
    elements.append(Spacer(1, 8))

    # ------------------------------------------------
    # Terms & Conditions and Bank details (concise)
    # ------------------------------------------------
    elements.append(Paragraph("<b>TERMS & CONDITIONS:</b>", style_h_left))
    elements.append(Spacer(1, 4))
    tc_paras = [
        "1. All Payments should be made as per the terms specified in the agreement and subject to realization of the same.",
        "2. Please quote the Invoice Number/s and exact amount break up details while remitting the payment.",
        "3. Kindly make the Payment through RTGS/NEFT. Bank wiring details as mentioned below.",
    ]
    for p in tc_paras:
        elements.append(Paragraph(p, style_small))
    elements.append(Spacer(1, 8))

    # Bank details (compact)
    bank_tbl = [
        ["BANK ACCOUNT NO.:", "123456789123456", "BANK NAME:", "HDFC BANK LTD."],
        ["IFSC CODE:", "HDFC0000421", "MICR CODE:", "56024321"],
    ]
    bank_table = Table(bank_tbl, colWidths=[30 * mm, 50 * mm, 30 * mm, 60 * mm])
    bank_table.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.white), ("FONTSIZE", (0, 0), (-1, -1), 9)]))
    elements.append(bank_table)
    elements.append(Spacer(1, 16))

    # Signature area
    sig_table = [
        ["", "", Paragraph("<b>For ABC DIGITAL PRIVATE LIMITED</b>", style_normal)],
        ["", "", Paragraph("Authorized Signatory", style_normal)],
    ]
    sig_tbl = Table(sig_table, colWidths=[60 * mm, 60 * mm, 70 * mm])
    sig_tbl.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    elements.append(sig_tbl)
    elements.append(Spacer(1, 10))

    # Footer small text
    footer_note = Paragraph(
        "Save paper, save trees… Please do not print this invoice unless it is absolutely necessary.",
        ParagraphStyle("footer", fontName="Helvetica", fontSize=8, alignment=TA_LEFT),
    )
    elements.append(footer_note)
    elements.append(Spacer(1, 6))

    # Bottom-center logo
    try:
        bottom_logo = Image(logo_path, width=34 * mm, height=12 * mm)
        bottom_logo_table = Table([[bottom_logo]], colWidths=[165 * mm])
        bottom_logo_table.setStyle(TableStyle([("ALIGN", (0, 0), (0, 0), "CENTER")]))
        elements.append(Spacer(1, 8))
        elements.append(bottom_logo_table)
    except Exception:
        # ignore if missing
        pass

    # ------------------------------------------------
    # Annexure (Detailed timesheet) — new page if requested
    # ------------------------------------------------
    if annexure:
        elements.append(PageBreak())
        elements.append(Paragraph("<b>ANNEXURE - DETAILED TIMESHEET / COST BREAKDOWN</b>", style_h_center))
        elements.append(Spacer(1, 8))

        # Timesheet header columns
        ts_cols = ["Sr No", "Name of the Associate", "E-Code", "Qty.", "Rate", "Amount (INR)"]
        ts_table = [ts_cols]
        for idx, row in g.reset_index(drop=True).iterrows():
            sr = str(idx + 1)
            name = row.get("employee_name", "")
            ecode = row.get("ecode", "")
            # desc = row.get("description", "")
            qty = f"{row.get('hours', 0):.2f}"
            rate = _fmt_money(row.get("hourly_rate", 0))
            amt = _fmt_money(row.get("line_total", 0))
            ts_table.append([sr, name, ecode, qty, rate, amt])

        # add totals row
        ts_table.append(["", "","", "Subtotal", f"", _fmt_money(sub_total)])

        ts_col_w = [15 * mm, 45 * mm, 30 * mm, 55 * mm, 18 * mm, 28 * mm]
        timesheet_tbl = Table(ts_table, colWidths=ts_col_w, repeatRows=1)
        timesheet_tbl.setStyle(
            TableStyle(
                [
                    ("GRID", (0, 0), (-1, -1), 0.25, colors.black),
                    ("BACKGROUND", (0, 0), (-1, 0), Color(0.92, 0.92, 0.92)),
                    ("ALIGN", (0, 0), (0, -1), "CENTER"),
                    ("ALIGN", (4, 1), (6, -1), "RIGHT"),
                    ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                    ("FONTSIZE", (0, 0), (-1, -1), 9),
                    ("LEFTPADDING", (0, 0), (-1, -1), 4),
                    ("RIGHTPADDING", (0, 0), (-1, -1), 6),
                ]
            )
        )
        elements.append(timesheet_tbl)

    # Build PDF
    doc.build(elements)
    buf.seek(0)
    return buf.getvalue()
