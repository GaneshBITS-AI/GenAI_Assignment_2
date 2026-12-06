"""Generate a tiny SYNTHETIC banking corpus (fictional banks) to smoke-test the pipeline end to end.
NOT the submission corpus - the group must ingest >= 100 real public PDFs/PPTs (see corpus/README.md)."""
from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from pptx import Presentation  # noqa: E402
from pptx.chart.data import CategoryChartData  # noqa: E402
from pptx.enum.chart import XL_CHART_TYPE  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402
from reportlab.lib import colors  # noqa: E402
from reportlab.lib.pagesizes import A4  # noqa: E402
from reportlab.lib.styles import getSampleStyleSheet  # noqa: E402
from reportlab.platypus import Image, PageBreak, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle  # noqa: E402

OUT = Path(__file__).parent / "fixtures"
DOCS = OUT / "corpus"
BANKS = {
    "Alpha Bank": {"crar": {"FY23": 16.1, "FY24": 17.4}, "gnpa": {"FY23": 3.9, "FY24": 2.8}, "nnpa": {"FY23": 1.1, "FY24": 0.7},
                   "casa": {"FY23": 44.2, "FY24": 42.8}, "nim": {"FY23": 3.4, "FY24": 3.6}, "pat": {"FY23": 8120, "FY24": 10450},
                   "digital": [71, 79, 86, 92], "branches": 1450},
    "Beta Bank": {"crar": {"FY23": 14.3, "FY24": 15.0}, "gnpa": {"FY23": 5.6, "FY24": 4.4}, "nnpa": {"FY23": 1.9, "FY24": 1.3},
                  "casa": {"FY23": 38.5, "FY24": 37.1}, "nim": {"FY23": 2.9, "FY24": 3.1}, "pat": {"FY23": 3410, "FY24": 4985},
                  "digital": [58, 66, 75, 83], "branches": 980},
}


def chart_png(title, labels, values, ylabel) -> bytes:
    fig, ax = plt.subplots(figsize=(6, 3.4), dpi=130)
    bars = ax.bar(labels, values, color="#2f6db5")
    ax.set_title(title, fontsize=13); ax.set_ylabel(ylabel, fontsize=11)
    for b, v in zip(bars, values):
        ax.text(b.get_x() + b.get_width() / 2, b.get_height() + 1, f"{v}%", ha="center", fontsize=11)
    ax.set_ylim(0, max(values) * 1.25); fig.tight_layout()
    buf = io.BytesIO(); fig.savefig(buf, format="png"); plt.close(fig)
    return buf.getvalue()


def flow_png(title, steps) -> bytes:
    fig, ax = plt.subplots(figsize=(7, 2.2), dpi=130); ax.axis("off"); ax.set_title(title, fontsize=13)
    for i, s in enumerate(steps):
        ax.text(0.1 + i * 0.27, 0.45, s, ha="center", va="center", fontsize=11, bbox=dict(boxstyle="round", fc="#e8f0fb"))
        if i < len(steps) - 1:
            ax.annotate("", xy=(0.22 + i * 0.27, 0.45), xytext=(0.17 + i * 0.27 + 0.05, 0.45), arrowprops=dict(arrowstyle="->"))
    buf = io.BytesIO(); fig.savefig(buf, format="png"); plt.close(fig)
    return buf.getvalue()


def annual_report(bank: str, d: dict, fy: str = "FY24"):
    ss = getSampleStyleSheet()
    fn = DOCS / f"{bank.replace(' ', '_')}_Annual_Report_{fy}.pdf"
    doc = SimpleDocTemplate(str(fn), pagesize=A4)
    el = [Paragraph(f"{bank} Integrated Annual Report 2023-24", ss["Title"]),
          Paragraph("Chairman's Message", ss["Heading1"]),
          Paragraph(f"Dear shareholders, {bank} delivered its strongest year. Net profit (PAT) rose to Rs {d['pat']['FY24']:,} crore "
                    f"from Rs {d['pat']['FY23']:,} crore, driven by healthy credit growth and lower provisions. Our network now "
                    f"spans {d['branches']:,} branches across India.", ss["BodyText"]), PageBreak(),
          Paragraph("Capital Adequacy and Asset Quality", ss["Heading1"]),
          Paragraph(f"The capital adequacy ratio (CRAR) under Basel III stood comfortably above the regulatory minimum. Asset quality "
                    f"improved as slippages moderated and recoveries from stressed assets accelerated.", ss["BodyText"]), Spacer(1, 10)]
    rows = [["Metric", "FY23", "FY24"], ["CRAR (%)", d["crar"]["FY23"], d["crar"]["FY24"]], ["Gross NPA (%)", d["gnpa"]["FY23"], d["gnpa"]["FY24"]],
            ["Net NPA (%)", d["nnpa"]["FY23"], d["nnpa"]["FY24"]], ["CASA ratio (%)", d["casa"]["FY23"], d["casa"]["FY24"]],
            ["Net interest margin (%)", d["nim"]["FY23"], d["nim"]["FY24"]]]
    t = Table(rows); t.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.grey), ("BACKGROUND", (0, 0), (-1, 0), colors.lightgrey)]))
    el += [Paragraph("Table 3: Key financial ratios", ss["Italic"]), t, PageBreak(),
           Paragraph("Digital Banking", ss["Heading1"]),
           Paragraph("Customers continue to migrate to digital channels; the chart below shows the share of transactions done digitally.", ss["BodyText"])]
    png = chart_png(f"{bank}: Share of digital transactions", ["FY21", "FY22", "FY23", "FY24"], d["digital"], "% of transactions")
    p = OUT / "tmp_chart.png"; p.write_bytes(png)
    el += [Image(str(p), width=400, height=227), Paragraph("Figure 2: Share of digital transactions (%)", ss["Italic"]), PageBreak(),
           Paragraph("Customer Onboarding (KYC)", ss["Heading1"]),
           Paragraph("Video KYC allows customers to open accounts remotely in line with RBI KYC directions.", ss["BodyText"])]
    fp = OUT / "tmp_flow.png"; fp.write_bytes(flow_png("Video KYC onboarding flow", ["Aadhaar OTP", "Video call", "PAN check", "Account live"]))
    el += [Image(str(fp), width=420, height=132), Paragraph("Figure 3: Video KYC onboarding flow", ss["Italic"])]
    doc.build(el)


def circular():
    ss = getSampleStyleSheet()
    fn = DOCS / "RBI_Circular_Consumer_Credit_Risk_Weights_2023.pdf"
    doc = SimpleDocTemplate(str(fn), pagesize=A4)
    doc.build([Paragraph("RBI/2023-24/85 DOR.STR.REC.57/21.06.001/2023-24", ss["Normal"]),
               Paragraph("Regulatory measures towards consumer credit and bank credit to NBFCs", ss["Title"]),
               Paragraph("The Reserve Bank has observed high growth in certain components of consumer credit. It has been decided to "
                         "increase the risk weights in respect of consumer credit exposure of commercial banks, including personal loans "
                         "but excluding housing loans, education loans, vehicle loans and loans secured by gold, by 25 percentage points "
                         "to 125 per cent. Credit card receivables of scheduled commercial banks shall attract a risk weight of 150 per cent.", ss["BodyText"])])


def investor_deck(bank: str, d: dict):
    prs = Presentation(); prs.slide_width, prs.slide_height = Inches(13.33), Inches(7.5)
    s = prs.slides.add_slide(prs.slide_layouts[0]); s.shapes.title.text = f"{bank} Investor Presentation Q4 FY24"
    s.placeholders[1].text = "Analyst meet, May 2024"
    s = prs.slides.add_slide(prs.slide_layouts[5]); s.shapes.title.text = "Profitability trend"
    cd = CategoryChartData(); cd.categories = ["FY23", "FY24"]; cd.add_series("Net profit (Rs crore)", (d["pat"]["FY23"], d["pat"]["FY24"]))
    s.shapes.add_chart(XL_CHART_TYPE.COLUMN_CLUSTERED, Inches(1), Inches(1.5), Inches(8), Inches(5), cd)
    s = prs.slides.add_slide(prs.slide_layouts[5]); s.shapes.title.text = "Asset quality"
    tb = s.shapes.add_table(3, 3, Inches(1), Inches(1.8), Inches(8), Inches(1.5)).table
    for r, row in enumerate([["Metric", "Q4 FY23", "Q4 FY24"], ["Gross NPA %", d["gnpa"]["FY23"], d["gnpa"]["FY24"]],
                             ["Net NPA %", d["nnpa"]["FY23"], d["nnpa"]["FY24"]]]):
        for c, v in enumerate(row):
            tb.cell(r, c).text = str(v)
    s.notes_slide.notes_text_frame.text = "Provision coverage ratio improved to 78 percent."
    s = prs.slides.add_slide(prs.slide_layouts[5]); s.shapes.title.text = "Branch distribution"
    png = chart_png("Branches by region", ["North", "South", "East", "West"], [31, 28, 17, 24], "% of branches")
    s.shapes.add_picture(io.BytesIO(png), Inches(1), Inches(1.5), Inches(8))
    prs.save(DOCS / f"{bank.replace(' ', '_')}_Investor_Presentation_Q4FY24.pptx")


def main():
    DOCS.mkdir(parents=True, exist_ok=True)
    for b, d in BANKS.items():
        annual_report(b, d); investor_deck(b, d)
    circular()
    for f in ("tmp_chart.png", "tmp_flow.png"):
        (OUT / f).unlink(missing_ok=True)
    with (OUT / "manifest.csv").open("w", newline="") as f:
        w = csv.writer(f); w.writerow(["file", "institution", "aliases", "doc_type", "fiscal_year", "source_url"])
        for b in BANKS:
            w.writerow([f"{b.replace(' ', '_')}_Annual_Report_FY24.pdf", b, b.split()[0], "annual_report", "2023-24", ""])
            w.writerow([f"{b.replace(' ', '_')}_Investor_Presentation_Q4FY24.pptx", b, b.split()[0], "financial_results", "FY24", ""])
        w.writerow(["RBI_Circular_Consumer_Credit_Risk_Weights_2023.pdf", "Reserve Bank of India", "RBI", "regulatory_circular", "FY24", ""])
    A, B = BANKS["Alpha Bank"], BANKS["Beta Bank"]
    g = [
        ("T01", "What was Alpha Bank's net profit in FY24?", f"Rs {A['pat']['FY24']:,} crore", "Alpha_Bank_Annual_Report_FY24.pdf", [1], "text"),
        ("T02", "How many branches does Beta Bank have?", f"{B['branches']:,} branches", "Beta_Bank_Annual_Report_FY24.pdf", [1], "text"),
        ("T03", "By how much did RBI increase risk weights on consumer credit?", "25 percentage points to 125 per cent", "RBI_Circular_Consumer_Credit_Risk_Weights_2023.pdf", [1], "text"),
        ("T04", "What risk weight applies to credit card receivables of scheduled commercial banks?", "150 per cent", "RBI_Circular_Consumer_Credit_Risk_Weights_2023.pdf", [1], "text"),
        ("T05", "What is video KYC used for at Alpha Bank?", "open accounts remotely in line with RBI KYC directions", "Alpha_Bank_Annual_Report_FY24.pdf", [4], "text"),
        ("T06", "What was Alpha Bank's CRAR in FY24?", f"{A['crar']['FY24']}%", "Alpha_Bank_Annual_Report_FY24.pdf", [2], "table"),
        ("T07", "What was Beta Bank's gross NPA ratio in FY23?", f"{B['gnpa']['FY23']}%", "Beta_Bank_Annual_Report_FY24.pdf", [2], "table"),
        ("T08", "What was the CASA ratio of Beta Bank in FY24?", f"{B['casa']['FY24']}%", "Beta_Bank_Annual_Report_FY24.pdf", [2], "table"),
        ("T09", "What was Alpha Bank's net NPA in Q4 FY24 according to the investor presentation?", f"{A['nnpa']['FY24']}%", "Alpha_Bank_Investor_Presentation_Q4FY24.pptx", [3], "table"),
        ("T10", "What was Beta Bank's net interest margin in FY24?", f"{B['nim']['FY24']}%", "Beta_Bank_Annual_Report_FY24.pdf", [2], "table"),
        ("T11", "What share of Alpha Bank transactions were digital in FY24 according to the chart?", f"{A['digital'][3]}%", "Alpha_Bank_Annual_Report_FY24.pdf", [3], "image"),
        ("T12", "What does the chart show for Beta Bank digital transaction share in FY21?", f"{B['digital'][0]}%", "Beta_Bank_Annual_Report_FY24.pdf", [3], "image"),
        ("T13", "What are the steps in the video KYC onboarding flow diagram?", "Aadhaar OTP, video call, PAN check, account live", "Alpha_Bank_Annual_Report_FY24.pdf", [4], "image"),
        ("T14", "What share of Beta Bank branches are in the South region per the chart?", "28%", "Beta_Bank_Investor_Presentation_Q4FY24.pptx", [4], "image"),
        ("T15", "What was Alpha Bank's net profit in FY23 shown in the profitability chart?", f"{A['pat']['FY23']}", "Alpha_Bank_Investor_Presentation_Q4FY24.pptx", [2], "image"),
    ]
    with (OUT / "golden_test.jsonl").open("w") as f:
        for qid, q, a, doc, pages, mod in g:
            f.write(json.dumps({"qid": qid, "question": q, "answer": a, "source_doc": doc, "source_pages": pages, "modality": mod}) + "\n")
    print(f"wrote {len(list(DOCS.iterdir()))} docs + manifest + {len(g)} golden questions in {OUT}")


if __name__ == "__main__":
    main()
