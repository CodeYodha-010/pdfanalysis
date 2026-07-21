import os
import sys
import time
import webbrowser
from datetime import datetime
from pathlib import Path
from dotenv import load_dotenv
from groq import Groq
from jinja2 import Environment, FileSystemLoader
from extractor import download_pdfs, extract_text, extract_info, generate_justifications, validate_value
from scorer import compute_final_score

PDF_URLS = [
    "https://nsearchives.nseindia.com/corporate/BHELCC_05062026113257_Info_to_SE_05_06_2026.pdf",
    "https://nsearchives.nseindia.com/corporate/BLUSPRING_05062026130923_Reg_30_-_SESI-BALCO.pdf",
    "https://nsearchives.nseindia.com/corporate/ETHOS_05062026160606_Disclosure_GST_Order.pdf",
    "https://nsearchives.nseindia.com/corporate/EDUTECH_05062026174716_Disclosure_Reg_30_EDUTECH_05062026.pdf",
    "https://www.bseindia.com/xml-data/corpfiling/AttachLive/cc79e53e-be66-400d-82db-6e88c3a42188.pdf"
]

BASE_DIR = Path(__file__).parent
PDF_DIR = BASE_DIR / "pdfs"
OUTPUT_DIR = BASE_DIR / "output"
TEMPLATE_DIR = BASE_DIR / "templates"


def main():
    load_dotenv(BASE_DIR / ".env")
    api_key = os.getenv("GROQ_API_KEY")
    model = os.getenv("MODEL_NAME", "llama-3.3-70b-versatile")

    if not api_key or api_key == "gsk_paste_your_key_here":
        print("[ERROR] Set GROQ_API_KEY in .env file")
        sys.exit(1)

    print("=" * 60)
    print("  Corporate Action Impact Scoring System")
    print("=" * 60)

    print("\n[1/5] Downloading PDFs...")
    pdf_paths = download_pdfs(PDF_URLS, PDF_DIR)
    if not pdf_paths:
        print("[ERROR] No PDFs downloaded. Exiting.")
        sys.exit(1)

    client = Groq(api_key=api_key)
    results = []

    print(f"\n[2/5] Extracting info from {len(pdf_paths)} PDFs...")
    for pdf_path in pdf_paths:
        fname = os.path.basename(pdf_path)
        print(f"\n  Processing: {fname}")
        text = extract_text(pdf_path)
        if not text:
            print(f"  [SKIP] No text extracted from {fname}")
            continue
        data = extract_info(text, client, model)

        # Validate the financial value
        if data.get("financial_value_cr") is not None:
            data["financial_value_cr"] = validate_value(
                data["financial_value_cr"], text
            )

        time.sleep(2)
        results.append(data)
        print(f"  -> {data.get('company_name', 'Unknown')} | {data.get('action_type', 'Other')} | Rs.{data.get('financial_value_cr', 'N/A')} Cr")

    print(f"\n[3/5] Scoring {len(results)} documents...")
    for data in results:
        score, factors = compute_final_score(data)
        data["score"] = score
        data["factors"] = factors

    print("\n[4/5] Generating justifications...")
    justifications = generate_justifications(results, client, model)
    for i, data in enumerate(results):
        data["justification"] = justifications[i] if i < len(justifications) else "No justification available"

    results.sort(key=lambda x: x["score"], reverse=True)
    for i, r in enumerate(results):
        r["rank"] = i + 1

    print(f"\n[5/5] Rendering report...")
    OUTPUT_DIR.mkdir(exist_ok=True)
    env = Environment(loader=FileSystemLoader(str(TEMPLATE_DIR)))
    template = env.get_template("report.html")
    html = template.render(results=results, date=datetime.now().strftime("%B %d, %Y %H:%M"))
    output_path = OUTPUT_DIR / "report.html"
    output_path.write_text(html, encoding="utf-8")
    print(f"  Report saved to: {output_path}")

    top3 = ", ".join(f"{r['company_name']} ({r['score']})" for r in results[:3])
    print(f"\n{'=' * 60}")
    print(f"  Top 3: {top3}")
    print(f"{'=' * 60}")

    try:
        webbrowser.open(output_path.as_uri())
    except Exception:
        pass


if __name__ == "__main__":
    main()
