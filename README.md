# Corporate Action Impact Scoring System

## What It Does

This system automatically downloads corporate announcement PDFs from NSE/BSE, extracts key information using AI (LLM), scores each announcement on a 1-10 impact scale, and generates a ranked HTML report.

**One command does everything:**
```
python main.py
```

## Tech Stack

| Component | Technology | Why |
|-----------|------------|-----|
| PDF Parsing | pymupdf | Fast, reliable text extraction |
| LLM Extraction | Groq API (Llama 3.3) | Fast inference, free tier |
| HTTP Requests | requests | Download PDFs with browser headers |
| HTML Templates | Jinja2 | Clean, dynamic report generation |
| Environment | python-dotenv | Secure API key management |

## How to Run

### Step 1: Get API Key
1. Go to https://console.groq.com
2. Sign up (free)
3. Create API key

### Step 2: Configure
```bash
# Copy template
cp .env.example .env

# Edit .env and add your key
GROQ_API_KEY=gsk_your_actual_key_here
MODEL_NAME=llama-3.3-70b-versatile
```

### Step 3: Install
```bash
pip install -r requirements.txt
```

### Step 4: Run
```bash
python main.py
```

The report opens automatically in your browser.

## What Happens When You Run

```
[1/5] Downloading PDFs...        # Downloads 5 PDFs from NSE/BSE
[2/5] Extracting info...         # LLM reads each PDF, extracts structured data
[3/5] Scoring...                 # Custom 5-factor scoring algorithm
[4/5] Generating justifications... # LLM writes 1-line impact summaries
[5/5] Rendering report...        # Generates color-coded HTML table
```

## Scoring Methodology

Each announcement gets a score from 1-10 based on 5 factors:

### Factor Weights

| Factor | Weight | What It Measures |
|--------|--------|------------------|
| Financial Significance | 40% | How big is the deal? |
| Nature of Action | 25% | Is it an order, penalty, or compliance? |
| Sector Sensitivity | 15% | Is it in a high-impact sector? |
| Revenue Contribution | 10% | Is it recurring or one-time? |
| Credibility | 10% | Is it a PSU or private company? |

### Scoring Rules

**Financial Significance (40%)**
- >= Rs.1,000 Cr: 10 points
- >= Rs.100 Cr: 8 points
- >= Rs.50 Cr: 6 points
- >= Rs.10 Cr: 5 points
- >= Rs.5 Cr: 3 points
- < Rs.5 Cr: 2 points

**Nature of Action (25%)**
- Order/Contract (>= Rs.5 Cr): 10 points
- Order/Contract (< Rs.5 Cr): 4 points
- Acquisition/Merger: 8 points
- Compliance/Disclosure: 5 points
- Penalty/Fine: 2 points

**Sector Sensitivity (15%)**
- Defense, Power, Infrastructure: 9 points
- Energy, Banking, Finance: 8 points
- Manufacturing, Tech, Engineering: 6 points
- Services, Education, Training: 3 points

**Revenue Contribution (10%)**
- Recurring revenue: 9 points
- One-time: 4 points
- Penalty: 2 points

**Credibility (10%)**
- PSU company (BHEL, NTPC, ONGC, etc.): 9 points
- Private company: 5 points

### Special Rules

**Mega-Order Bonus:**
- Orders >= Rs.10,000 Cr: +0.6 points
- Orders >= Rs.1,000 Cr: +0.3 points

**Negative Action Penalty:**
- Penalties and fines: Score multiplied by 0.4

### Final Formula

```
base = (F1 x 0.40) + (F2 x 0.25) + (F3 x 0.15) + (F4 x 0.10) + (F5 x 0.10)

# Apply mega-order bonus
if value >= 10000: base += 0.6
elif value >= 1000: base += 0.3

# Apply negative penalty
if action is penalty: base *= 0.4

final_score = round(base, 2)
```

## Expected Output

```
Rank 1: BHEL           9.2   Rs.21,000 Cr   Order Win
Rank 2: Bluspring      8.9   Rs.2,049 Cr    Order Win
Rank 3: Edutech        3.65  Rs.1.5 Cr      Order Win
Rank 4: DMR            3.6   Rs.2.59 Cr     Order Win
Rank 5: Ethos          1.1   Rs.2.15 Cr     Penalty
```

## Folder Structure

```
pdf-scorer/
├── main.py              # Entry point - runs the full pipeline
├── extractor.py         # Downloads PDFs, extracts text, calls LLM
├── scorer.py            # 5-factor scoring algorithm
├── templates/
│   └── report.html      # HTML report template
├── output/
│   └── report.html      # Generated report (auto-created)
├── pdfs/                # Downloaded PDFs (auto-created)
├── requirements.txt     # Python dependencies
├── .env.example         # Template for API key
├── .env                 # Your API key (not committed)
└── README.md            # This file
```

## Key Design Decisions

1. **Why Groq over OpenAI?** - Free tier, fast inference, good enough for structured extraction
2. **Why pymupdf over PyPDF2?** - Better text extraction, handles Indian PDF formats
3. **Why 5 factors?** - Balances simplicity with comprehensiveness
4. **Why mega-order bonus?** - Massive orders (Rs.21,000 Cr) have outsized market impact beyond raw value

## Interview Talking Points

**If asked about the scoring:**
> "I designed a 5-factor scoring model with weights based on market impact research. The heaviest weight (40%) goes to financial significance because deal size is the primary driver of stock price movement."

**If asked about LLM extraction:**
> "I used structured prompting with explicit conversion rules because LLMs often confuse Indian number formats. For example, Rs.2,15,78,391 needs to be converted to 2.15 crores, not 21.5. I added regex-based validation as a fallback."

**If asked about challenges:**
> "Two main challenges: (1) NSE blocks raw requests, so I added browser headers. (2) LLM extraction is non-deterministic, so I added retry logic and regex validation."

**If asked about the mega-order bonus:**
> "A Rs.21,000 Cr EPC order is more market-moving than a Rs.2,000 Cr recurring O&M contract, even though the O&M provides more stable revenue. The bonus captures this outsized impact."
