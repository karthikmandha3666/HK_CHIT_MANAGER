"""Pure-Python PDF 1.4 receipt generator with deterministic verification matrix."""

import hashlib
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal


@dataclass(slots=True)
class ReceiptAllocationLine:
    """Single scheme due allocation rendered on a company receipt PDF."""

    scheme_code: str
    scheme_name: str
    ticket_number: int
    instalment_number: int
    due_date: date
    allocated_amount_inr: Decimal


@dataclass(slots=True)
class ReceiptPdfData:
    """Complete structured payload used to render a PDF receipt."""

    company_name: str
    company_legal_name: str
    company_reg_number: str | None
    company_contact_phone: str | None
    receipt_number: str
    verification_code: str
    status: str
    cancellation_reason: str | None
    member_code: str
    member_name: str
    member_mobile: str
    payment_mode: str
    amount_inr: Decimal
    transaction_date: date
    approved_at: datetime
    external_transaction_ref: str | None
    provisional_ack_number: str | None
    allocations: list[ReceiptAllocationLine]


def _pdf_escape(value: str) -> str:
    ascii_safe = value.encode("latin-1", errors="replace").decode("latin-1")
    return ascii_safe.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _draw_text(
    lines: list[str], x: float, y: float, text: str, *, font: str = "F1", size: int = 10
) -> None:
    lines.append(f"BT /{font} {size} Tf 1 0 0 1 {x:.2f} {y:.2f} Tm ({_pdf_escape(text)}) Tj ET")


def _draw_verification_matrix(
    lines: list[str], verification_code: str, x0: float, y0: float, cell: float = 4.0
) -> None:
    """Draw a deterministic 15x15 verification matrix block representing the receipt QR payload."""
    digest = hashlib.sha256(verification_code.encode("utf-8")).digest()
    lines.append("0.08 0.14 0.24 rg")
    size = 15
    for row in range(size):
        for col in range(size):
            # Finder squares in three corners + deterministic hash bits inside
            in_tl = row < 4 and col < 4
            in_tr = row < 4 and col >= size - 4
            in_bl = row >= size - 4 and col < 4
            if in_tl or in_tr or in_bl:
                border = (
                    (row in (0, 3) and (col < 4 or col >= size - 4))
                    or (col in (0, 3) and (row < 4 or row >= size - 4))
                    or (row in (size - 4, size - 1) and col < 4)
                    or (col in (size - 4, size - 1) and row < 4)
                    or (row in (1, 2) and col in (1, 2))
                )
                filled = border
            else:
                bit_index = (row * size + col) % (len(digest) * 8)
                byte_val = digest[bit_index // 8]
                filled = bool((byte_val >> (bit_index % 8)) & 1)
            if filled:
                rx = x0 + col * cell
                ry = y0 + (size - 1 - row) * cell
                lines.append(f"{rx:.2f} {ry:.2f} {cell:.2f} {cell:.2f} re f")


def build_receipt_pdf_bytes(data: ReceiptPdfData) -> bytes:
    """Build a valid multi-object %PDF-1.4 document with Helvetica & Courier Type1 fonts."""
    ops: list[str] = []

    # Navy header band
    ops.append("0.00 0.08 0.16 rg")
    ops.append("36 742 523 64 re f")
    ops.append("1.00 1.00 1.00 rg")
    _draw_text(ops, 50, 784, data.company_name[:60], font="F2", size=15)
    _draw_text(ops, 50, 766, f"{data.company_legal_name[:66]}", font="F1", size=9)
    reg_line = f"Reg: {data.company_reg_number or 'N/A'}"
    if data.company_contact_phone:
        reg_line += f"  |  Contact: {data.company_contact_phone}"
    _draw_text(ops, 50, 752, reg_line, font="F1", size=8)

    # Status stamp
    is_cancelled = data.status == "CANCELLED_ON_REVERSAL"
    if is_cancelled:
        ops.append("0.75 0.14 0.14 rg")
        _draw_text(ops, 425, 782, "CANCELLED / REVERSED", font="F2", size=11)
    else:
        ops.append("0.20 0.85 0.56 rg")
        _draw_text(ops, 435, 782, "OFFICIAL RECEIPT", font="F2", size=11)

    # Reset text color to slate
    ops.append("0.10 0.15 0.22 rg")
    _draw_text(ops, 36, 718, "Receipt Number:", font="F2", size=10)
    _draw_text(ops, 140, 718, data.receipt_number, font="F3", size=11)
    _draw_text(ops, 340, 718, "Verification Code:", font="F2", size=10)
    _draw_text(ops, 445, 718, data.verification_code, font="F3", size=10)

    _draw_text(
        ops,
        36,
        698,
        f"Issued At: {data.approved_at.strftime('%Y-%m-%d %H:%M UTC')}",
        font="F1",
        size=9,
    )
    _draw_text(
        ops, 340, 698, f"Transaction Date: {data.transaction_date.isoformat()}", font="F1", size=9
    )

    # Divider line
    ops.append("0.82 0.86 0.91 RG 1 w 36 686 m 559 686 l S")

    # Member & Payment summary block
    _draw_text(ops, 36, 666, "Member Details", font="F2", size=11)
    _draw_text(ops, 36, 648, f"Name: {data.member_name} ({data.member_code})", font="F1", size=10)
    _draw_text(ops, 36, 632, f"Mobile: {data.member_mobile}", font="F1", size=10)

    _draw_text(ops, 320, 666, "Approved Payment Summary", font="F2", size=11)
    _draw_text(ops, 320, 648, f"Payment Mode: {data.payment_mode}", font="F1", size=10)
    _draw_text(ops, 320, 632, f"Amount Settled: INR {data.amount_inr:,.2f}", font="F2", size=11)
    if data.external_transaction_ref:
        _draw_text(
            ops,
            320,
            616,
            f"Bank / UTR Ref: {data.external_transaction_ref[:30]}",
            font="F1",
            size=9,
        )
    elif data.provisional_ack_number:
        _draw_text(
            ops, 320, 616, f"Agent Ack Ref: {data.provisional_ack_number}", font="F1", size=9
        )

    if is_cancelled and data.cancellation_reason:
        ops.append("0.75 0.14 0.14 rg")
        _draw_text(
            ops,
            36,
            596,
            f"REVERSAL NOTICE: {data.cancellation_reason[:85]}",
            font="F2",
            size=9,
        )
        ops.append("0.10 0.15 0.22 rg")

    # Allocations table header
    y = 568.0
    ops.append("0.94 0.96 0.98 rg")
    ops.append(f"36 {y - 6:.2f} 523 22 re f")
    ops.append("0.10 0.15 0.22 rg")
    _draw_text(ops, 42, y, "Scheme Code & Name", font="F2", size=9)
    _draw_text(ops, 280, y, "Ticket", font="F2", size=9)
    _draw_text(ops, 335, y, "Instalment", font="F2", size=9)
    _draw_text(ops, 405, y, "Due Date", font="F2", size=9)
    _draw_text(ops, 480, y, "Settled (INR)", font="F2", size=9)

    y -= 24.0
    for line in data.allocations[:16]:
        label = f"{line.scheme_code} - {line.scheme_name}"[:38]
        _draw_text(ops, 42, y, label, font="F1", size=9)
        _draw_text(ops, 280, y, f"#{line.ticket_number}", font="F1", size=9)
        _draw_text(ops, 335, y, f"Inst #{line.instalment_number}", font="F1", size=9)
        _draw_text(ops, 405, y, line.due_date.isoformat(), font="F1", size=9)
        _draw_text(ops, 480, y, f"INR {line.allocated_amount_inr:,.2f}", font="F3", size=9)
        y -= 18.0

    ops.append("0.82 0.86 0.91 RG 1 w 36 175 m 559 175 l S")

    # Verification QR-matrix block & technology disclaimer
    _draw_verification_matrix(ops, data.verification_code, 482.0, 96.0, cell=4.2)
    ops.append("0.15 0.20 0.28 rg")
    _draw_text(ops, 36, 152, "Verify Receipt Authenticity", font="F2", size=10)
    _draw_text(
        ops,
        36,
        136,
        f"Verification Code: {data.verification_code}  |  Status: {data.status}",
        font="F3",
        size=9,
    )
    _draw_text(
        ops,
        36,
        118,
        f"Issued exclusively by {data.company_name[:48]} after Company Admin verification.",
        font="F1",
        size=8,
    )
    _draw_text(
        ops,
        36,
        104,
        "Technology platform by HK Chit Manager. Does not hold funds or operate chit schemes.",
        font="F1",
        size=8,
    )

    stream_bytes = "\n".join(ops).encode("latin-1")

    objects: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        b"2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n",
        (
            b"3 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
            b"/Resources << /Font << /F1 4 0 R /F2 5 0 R /F3 6 0 R >> >> "
            b"/Contents 7 0 R >> endobj\n"
        ),
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >> endobj\n",
        b"6 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
        (
            f"7 0 obj << /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        ),
    ]

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    pdf.extend(
        (f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n").encode(
            "ascii"
        )
    )
    return bytes(pdf)


@dataclass(slots=True)
class ReportPdfData:
    """Structured tabular financial/reconciliation report exported to PDF."""

    company_name: str
    report_title: str
    filter_summary: str
    kpis: list[tuple[str, str]]
    headers: list[str]
    rows: list[list[str]]


def build_report_pdf_bytes(data: ReportPdfData) -> bytes:
    """Build a valid multi-page %PDF-1.4 tabular report document using Type1 fonts."""
    rows_per_page = 32
    chunks = [
        data.rows[i : i + rows_per_page] for i in range(0, max(1, len(data.rows)), rows_per_page)
    ]
    if not data.rows:
        chunks = [[]]

    col_count = max(1, len(data.headers))
    table_width = 523.0
    col_width = table_width / col_count
    char_cap = max(8, int(col_width / 5.1))

    page_streams: list[bytes] = []
    for page_idx, chunk in enumerate(chunks, start=1):
        ops: list[str] = []
        ops.append("0.00 0.08 0.16 rg")
        ops.append("36 750 523 56 re f")
        ops.append("1.00 1.00 1.00 rg")
        _draw_text(ops, 48, 785, data.company_name[:58], font="F2", size=13)
        _draw_text(ops, 48, 767, data.report_title[:68], font="F1", size=10)
        _draw_text(
            ops,
            490,
            767,
            f"Page {page_idx}/{len(chunks)}",
            font="F1",
            size=9,
        )

        ops.append("0.15 0.20 0.28 rg")
        _draw_text(ops, 36, 730, data.filter_summary[:95], font="F1", size=9)

        y = 708.0
        if page_idx == 1 and data.kpis:
            kpi_line = "   |   ".join(f"{k}: {v}" for k, v in data.kpis[:4])
            _draw_text(ops, 36, y, kpi_line[:102], font="F2", size=9)
            y -= 22.0

        ops.append("0.93 0.95 0.97 rg")
        ops.append(f"36 {y - 6:.2f} 523 20 re f")
        ops.append("0.08 0.14 0.24 rg")
        for idx, head in enumerate(data.headers):
            _draw_text(ops, 40 + idx * col_width, y, head[:char_cap], font="F2", size=8)
        y -= 20.0

        if not chunk:
            _draw_text(ops, 40, y, "No records match the selected filters.", font="F1", size=9)
        else:
            for row in chunk:
                for idx in range(col_count):
                    cell = row[idx] if idx < len(row) else ""
                    _draw_text(ops, 40 + idx * col_width, y, cell[:char_cap], font="F1", size=8)
                y -= 16.0

        ops.append("0.25 0.30 0.38 rg")
        _draw_text(
            ops,
            36,
            42,
            "Generated by HK Chit Manager (Source-of-truth backend financial aggregation).",
            font="F1",
            size=8,
        )
        page_streams.append("\n".join(ops).encode("latin-1"))

    page_obj_nums: list[int] = []
    dynamic_objs: list[bytes] = []
    next_num = 6
    for stream_bytes in page_streams:
        p_num = next_num
        c_num = next_num + 1
        next_num += 2
        page_obj_nums.append(p_num)
        dynamic_objs.append(
            (
                f"{p_num} 0 obj << /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] "
                f"/Resources << /Font << /F1 3 0 R /F2 4 0 R /F3 5 0 R >> >> "
                f"/Contents {c_num} 0 R >> endobj\n"
            ).encode("ascii")
        )
        dynamic_objs.append(
            f"{c_num} 0 obj << /Length {len(stream_bytes)} >>\nstream\n".encode("ascii")
            + stream_bytes
            + b"\nendstream\nendobj\n"
        )

    kids = " ".join(f"{n} 0 R" for n in page_obj_nums)
    objects: list[bytes] = [
        b"1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n",
        f"2 0 obj << /Type /Pages /Kids [{kids}] /Count {len(page_obj_nums)} >> endobj\n".encode(
            "ascii"
        ),
        b"3 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica >> endobj\n",
        b"4 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >> endobj\n",
        b"5 0 obj << /Type /Font /Subtype /Type1 /BaseFont /Courier >> endobj\n",
        *dynamic_objs,
    ]

    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj in objects:
        offsets.append(len(pdf))
        pdf.extend(obj)

    xref_pos = len(pdf)
    pdf.extend(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    pdf.extend(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        pdf.extend(f"{off:010d} 00000 n \n".encode("ascii"))

    pdf.extend(
        (f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n").encode(
            "ascii"
        )
    )
    return bytes(pdf)
