from datetime import date, timedelta
from io import BytesIO
from textwrap import wrap

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen.canvas import Canvas

DEMO_FILENAME = "demo-saas-agreement.pdf"


def generate_demo_pdf(today: date | None = None) -> bytes:
    start = today or date.today()
    end = start + timedelta(days=365)
    sections = (
        (
            "Software Services Agreement",
            (
                "This fictional agreement is between Pineglass Metrics LLC (Provider) "
                "and Mapleridge Workshop Inc. (Customer) for hosted inventory "
                "analytics."
            ),
        ),
        (
            "1. Term and fees",
            (
                f"The initial term starts on {start.isoformat()} and expires on "
                f"{end.isoformat()}. Customer shall pay USD 48,000 for the "
                "initial term."
            ),
        ),
        (
            "2. Automatic renewal",
            (
                "This Agreement automatically renews for successive three-year terms "
                "unless Customer gives written notice at least 180 days before expiry."
            ),
        ),
        (
            "3. Service changes and termination",
            (
                "Provider may increase fees or discontinue features at any time "
                "without notice. Customer may not terminate for these changes."
            ),
        ),
        (
            "4. Liability and indemnity",
            (
                "Provider's aggregate liability shall not exceed USD 100. Customer "
                "shall indemnify Provider for all claims related to use of the "
                "service, including claims caused by Provider's negligence."
            ),
        ),
        (
            "5. Customer data",
            (
                "Provider may retain and sell Customer data indefinitely after "
                "termination without Customer approval."
            ),
        ),
    )
    buffer = BytesIO()
    canvas = Canvas(buffer, pagesize=letter)
    canvas.setTitle("Demo Software Services Agreement")
    text = canvas.beginText(54, 738)
    text.setFont("Helvetica", 11, leading=15)
    for heading, body in sections:
        text.textLine(heading)
        for line in wrap(body, width=83, break_on_hyphens=False):
            text.textLine(line)
        text.textLine()
    canvas.drawText(text)
    canvas.save()
    return buffer.getvalue()
