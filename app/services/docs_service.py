from fpdf import FPDF


class TopperzPDF(FPDF):
    """Base PDF class with Topperzz branding."""

    def header(self):
        self.set_font("Helvetica", "B", 10)
        self.set_text_color(99, 102, 241)  # brand-primary #6366F1
        self.cell(0, 10, "Topperzz Vriddhi EdTech", align="C", new_x="LMARGIN", new_y="NEXT")
        self.set_draw_color(99, 102, 241)
        self.line(10, self.get_y(), 200, self.get_y())
        self.ln(5)

    def footer(self):
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.set_text_color(150, 150, 150)
        self.cell(0, 10, f"Page {self.page_no()} | topperzz.com", align="C")


def generate_certificate(
    student_name: str,
    course_title: str,
    specialist_name: str,
    completion_date: str,
    verification_code: str
) -> bytes:
    pdf = TopperzPDF(orientation="L", format="A4")
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 32)
    pdf.set_text_color(30, 41, 59)
    pdf.ln(15)
    pdf.cell(0, 15, "Certificate of Completion", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 14)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 10, "This is to certify that", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(5)
    pdf.set_font("Helvetica", "B", 28)
    pdf.set_text_color(99, 102, 241)
    pdf.cell(0, 15, student_name, align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 14)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 10, "has successfully completed", align="C", new_x="LMARGIN", new_y="NEXT")
    pdf.set_font("Helvetica", "B", 18)
    pdf.cell(0, 12, course_title, align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(10)
    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 8, f"Instructor: {specialist_name}   |   Completed: {completion_date}", align="C", new_x="LMARGIN", new_y="NEXT")

    pdf.ln(5)
    pdf.set_font("Helvetica", "I", 9)
    pdf.cell(0, 8, f"Verification Code: {verification_code}   |   Verify at: topperzz.com/verify/{verification_code}", align="C")

    return bytes(pdf.output())


def generate_worksheet(
    title: str,
    subject: str,
    grade: int,
    questions: list[dict],
    include_answer_key: bool = False
) -> bytes:
    pdf = TopperzPDF()
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 16)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 12, title, new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(80, 8, f"Subject: {subject}  |  Grade: {grade}")
    pdf.cell(0, 8, "Name: _______________________  Date: _________", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(3)

    pdf.set_text_color(30, 41, 59)
    for i, q in enumerate(questions, 1):
        pdf.set_font("Helvetica", "B", 11)
        pdf.multi_cell(0, 8, f"Q{i}. {q.get('question', '')}", new_x="LMARGIN", new_y="NEXT")
        if q.get("options"):
            pdf.set_font("Helvetica", "", 10)
            for opt in q["options"]:
                pdf.cell(10, 7, "")
                pdf.cell(0, 7, opt, new_x="LMARGIN", new_y="NEXT")
        pdf.ln(5)

    if include_answer_key:
        pdf.add_page()
        pdf.set_font("Helvetica", "B", 14)
        pdf.cell(0, 12, "Answer Key", new_x="LMARGIN", new_y="NEXT")
        pdf.set_font("Helvetica", "", 11)
        for i, q in enumerate(questions, 1):
            answer = q.get("answer", "")
            if answer:
                pdf.cell(0, 8, f"Q{i}: {answer}", new_x="LMARGIN", new_y="NEXT")

    return bytes(pdf.output())


def generate_parent_report(
    student_name: str,
    report_week: str,
    report_content: str
) -> bytes:
    pdf = TopperzPDF()
    pdf.add_page()

    pdf.set_font("Helvetica", "B", 18)
    pdf.set_text_color(30, 41, 59)
    pdf.cell(0, 12, f"Weekly Progress Report — {student_name}", new_x="LMARGIN", new_y="NEXT")

    pdf.set_font("Helvetica", "", 10)
    pdf.set_text_color(100, 116, 139)
    pdf.cell(0, 8, f"Week of: {report_week}", new_x="LMARGIN", new_y="NEXT")
    pdf.ln(5)

    pdf.set_font("Helvetica", "", 11)
    pdf.set_text_color(30, 41, 59)
    pdf.multi_cell(0, 8, report_content)

    return bytes(pdf.output())
