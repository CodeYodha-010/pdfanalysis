import os
import json
import re
import time
import requests
import fitz
from groq import Groq

NSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/pdf,*/*",
    "Referer": "https://nsearchives.nseindia.com/"
}

BSE_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
                  "AppleWebKit/537.36 (KHTML, like Gecko) "
                  "Chrome/120.0.0.0 Safari/537.36",
    "Accept": "application/pdf,*/*",
    "Referer": "https://www.bseindia.com/"
}

SYSTEM_PROMPT = """You are a financial analyst. Extract info from this corporate announcement. Return ONLY valid JSON, no markdown.

CRITICAL RULES for financial_value_cr:
1. Amount MUST be in INDIAN CRORES (1 Crore = 10 million = 100 lakh)
2. Conversion: financial_value_cr = actual_rupees / 10000000
3. Examples:
   - "₹2,15,78,391" → 2.15 (NOT 21.5, NOT 215)
   - "₹2,58,91,500" → 2.59 (NOT 25.9, NOT 259)
   - "₹1,50,90,000" → 1.50
   - "₹21,000 crore" → 21000
   - "₹21,000 Cr" → 21000
   - "₹2,049.8 crore" → 2049.8
4. NEVER move decimal point to the right
5. If amount is in lakh (e.g., "₹215 lakh"), convert: 215/100 = 2.15
6. If amount is unclear, return null (NOT 0)

JSON format:
{
  "company_name": "string",
  "action_type": "Order Win" | "Contract" | "Penalty" | "Compliance" | "Acquisition" | "Other",
  "financial_value_cr": number or null,
  "sector": "string",
  "is_positive": true/false,
  "is_recurring": true/false,
  "summary": "1-line summary"
}

PDF Text:
"""

JUSTIFICATION_PROMPT_TEMPLATE = """You are a financial analyst. Generate a 1-line impact justification for each corporate announcement.
Return ONLY a valid JSON array of exactly {count} strings, no markdown.

Announcements:
{items}
"""


def _regex_extract_value(text):
    """Fallback: extract financial value from raw PDF text using regex."""
    patterns = [
        # "Rs. 21,000 Crore" or "Rs 21,000 Crore"
        r'Rs\.?\s*([\d,]+(?:\.\d+)?)\s*(?:Crore|Crores|cr\.?|Cr\.?)',
        # "INR 21,000 Crore"
        r'INR\s*([\d,]+(?:\.\d+)?)\s*(?:Crore|Crores|cr\.?|Cr\.?)',
        # "Rs. 15,00,000" (lakhs → crores)
        r'Rs\.?\s*([\d,]+(?:\.\d+)?)\s*$',
        # Plain "21,000 crore"
        r'([\d,]+(?:\.\d+)?)\s*(?:crore|cr)',
    ]
    for pat in patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            raw = match.group(1).replace(",", "")
            try:
                val = float(raw)
                if val > 0:
                    return val
            except ValueError:
                continue
    return None


def _regex_extract_company(text):
    """Extract company name from PDF text using common patterns."""
    patterns = [
        r'(?:Company\s*Name|Registered\s*Office)[:\s]+([^\n]+)',
        r'(?:Bharat Heavy Electricals|Bluspring|Ethos|Edutech|DMR)',
    ]
    for pat in patterns:
        match = re.search(pat, text, re.IGNORECASE)
        if match:
            return match.group(0).strip()
    return None


def download_pdfs(urls, pdf_dir):
    os.makedirs(pdf_dir, exist_ok=True)
    paths = []
    for i, url in enumerate(urls):
        filename = url.split("/")[-1]
        filepath = os.path.join(pdf_dir, filename)
        if os.path.exists(filepath):
            print(f"  [SKIP] {filename} already exists")
            paths.append(filepath)
            continue
        try:
            headers = BSE_HEADERS if "bseindia.com" in url else NSE_HEADERS
            print(f"  [DOWNLOAD] {filename}...")
            resp = requests.get(url, headers=headers, timeout=30)
            resp.raise_for_status()
            with open(filepath, "wb") as f:
                f.write(resp.content)
            print(f"  [OK] {filename} ({len(resp.content)} bytes)")
            paths.append(filepath)
        except Exception as e:
            print(f"  [ERROR] Failed to download {filename}: {e}")
        if i < len(urls) - 1:
            time.sleep(1)
    return paths


def extract_text(pdf_path):
    try:
        doc = fitz.open(pdf_path)
        text = ""
        for page in doc:
            text += page.get_text()
        doc.close()
        return text.strip()
    except Exception as e:
        print(f"  [ERROR] Failed to extract text from {pdf_path}: {e}")
        return ""


def validate_value(value_cr, pdf_text):
    """
    Sanity check for LLM decimal errors.
    Common mistake: confusing lakh and crore.
    """
    if value_cr is None:
        return None

    text_lower = pdf_text.lower()

    # If value seems too high but PDF uses lakh notation
    if value_cr > 100 and "lakh" in text_lower and "crore" not in text_lower:
        return value_cr / 100

    # If value is between 10-100 but PDF has Indian number format
    # (commas at positions suggesting lakhs, not crores)
    if 10 <= value_cr <= 100:
        if re.search(r'\d+,\d{2},\d{2},\d{3}', pdf_text):
            return value_cr / 10

    return value_cr


def _fix_financial_value(data, raw_text):
    """Post-process: validate and fix financial_value_cr using regex fallback."""
    val = data.get("financial_value_cr")

    # If LLM returned 0 or None, try regex extraction from raw PDF text
    if val is None or val == 0:
        regex_val = _regex_extract_value(raw_text)
        if regex_val is not None:
            data["financial_value_cr"] = validate_value(regex_val, raw_text)
            return data
        return data

    # Apply validation to detect 10x decimal errors
    data["financial_value_cr"] = validate_value(val, raw_text)

    return data


def extract_info(text, client, model, max_retries=3):
    default = {
        "company_name": "Unknown",
        "action_type": "Other",
        "financial_value_cr": None,
        "currency": "INR",
        "sector": "Other",
        "is_positive": None,
        "is_recurring": None,
        "execution_timeline": None,
        "summary": "Unable to extract information"
    }
    if not text:
        return default

    truncated = text[:8000]

    for attempt in range(max_retries):
        try:
            response = client.chat.completions.create(
                model=model,
                messages=[
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": truncated}
                ],
                temperature=0.1,
                max_tokens=1000
            )
            raw = response.choices[0].message.content.strip()
            if raw.startswith("```"):
                raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
            data = json.loads(raw)

            for key in default:
                if key not in data:
                    data[key] = default[key]

            data = _fix_financial_value(data, text)

            if "Penalty" in str(data.get("action_type", "")):
                val = data.get("financial_value_cr")
                if val and val > 50:
                    print(f"  [WARN] Suspicious penalty value: {val} Cr, setting to None")
                    data["financial_value_cr"] = None

            # If LLM returned 0 or None but regex can find value, use it
            if data.get("financial_value_cr") is None or data.get("financial_value_cr") == 0:
                regex_val = _regex_extract_value(text)
                if regex_val is not None:
                    data["financial_value_cr"] = regex_val
                    print(f"  [FIX] Regex extracted value: {regex_val} Cr")

            # Validate: if value is still 0 or None for an order/contract, retry
            action = str(data.get("action_type", "")).lower()
            val = data.get("financial_value_cr")
            if (val is None or val == 0) and ("order" in action or "contract" in action):
                if attempt < max_retries - 1:
                    print(f"  [RETRY] Order with no value, attempt {attempt + 2}/{max_retries}...")
                    time.sleep(2)
                    continue

            return data

        except (json.JSONDecodeError, Exception) as e:
            print(f"  [WARN] Attempt {attempt + 1}/{max_retries} failed: {e}")
            if attempt < max_retries - 1:
                time.sleep(2)
            else:
                return default

    return default


def generate_justifications(results, client, model):
    time.sleep(2)
    default_justifications = ["No justification available."] * len(results)
    try:
        items = []
        for r in results:
            items.append(f"- {r.get('company_name', 'Unknown')} | "
                         f"{r.get('action_type', 'Other')} | "
                         f"Score: {r.get('score', 0)}")
        prompt = JUSTIFICATION_PROMPT_TEMPLATE.format(
            count=len(results),
            items="\n".join(items)
        )
        response = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "system", "content": "You are a financial analyst. Return ONLY a valid JSON array of strings, no markdown."},
                {"role": "user", "content": prompt}
            ],
            temperature=0.2,
            max_tokens=1500
        )
        raw = response.choices[0].message.content.strip()
        if raw.startswith("```"):
            raw = raw.split("\n", 1)[1].rsplit("```", 1)[0].strip()
        justifications = json.loads(raw)
        if isinstance(justifications, list) and len(justifications) == len(results):
            return justifications
        print(f"  [WARN] Expected {len(results)} justifications, got {len(justifications) if isinstance(justifications, list) else type(justifications)}")
        return default_justifications
    except Exception as e:
        print(f"  [WARN] Justification generation failed: {e}")
        return default_justifications
