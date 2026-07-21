PSU_COMPANIES = [
    "BHEL", "NTPC", "ONGC", "IOCL", "SAIL",
    "BEL", "HAL", "GAIL", "BPCL", "NTPC",
    "COAL INDIA", "POWER GRID", "RECLIRE", "PFC",
    "HINDUSTAN COPPER", "NMDC", "MOIL", "RITES",
    "IRCON", "RVNL", "NAVNITRIPCO", "HECL",
    "MECON", "BHEL", "THDC", "EESL"
]

WEIGHTS = {
    "financial": 0.40,
    "action": 0.25,
    "sector": 0.15,
    "revenue": 0.10,
    "credibility": 0.10
}


def score_financial(value_cr):
    if value_cr is None:
        return 3
    if value_cr >= 1000:
        return 10
    if value_cr >= 100:
        return 8
    if value_cr >= 50:
        return 6
    if value_cr >= 10:
        return 5
    if value_cr >= 5:
        return 3
    return 2


def score_action_type(action_type, financial_value_cr=None):
    if not action_type:
        return 4
    action_lower = action_type.lower()
    if "order" in action_lower or "contract" in action_lower:
        if financial_value_cr is not None and financial_value_cr < 5:
            return 4
        return 10
    if "acquisition" in action_lower or "merger" in action_lower:
        return 8
    if "compliance" in action_lower or "disclosure" in action_lower:
        return 5
    if "penalty" in action_lower or "fine" in action_lower:
        return 2
    return 4


def score_sector(sector):
    if not sector:
        return 5
    sector_lower = sector.lower()
    if any(s in sector_lower for s in ["defense", "power", "infrastructure", "infra"]):
        return 9
    if any(s in sector_lower for s in ["energy", "banking", "finance", "oil", "gas"]):
        return 8
    if any(s in sector_lower for s in ["manufacturing", "tech", "engineering", "industrial"]):
        return 6
    if any(s in sector_lower for s in ["services", "education", "training", "consulting"]):
        return 3
    return 5


def score_revenue(is_recurring, action_type):
    if is_recurring is None:
        return 3
    if is_recurring:
        return 9
    if action_type and "penalty" in action_type.lower():
        return 2
    return 4


def score_credibility(company_name):
    if not company_name:
        return 5
    name_upper = company_name.upper()
    for psu in PSU_COMPANIES:
        if psu in name_upper:
            return 9
    return 5


def compute_final_score(data):
    f1 = score_financial(data.get("financial_value_cr"))
    f2 = score_action_type(data.get("action_type"), data.get("financial_value_cr"))
    f3 = score_sector(data.get("sector"))
    f4 = score_revenue(data.get("is_recurring"), data.get("action_type"))
    f5 = score_credibility(data.get("company_name"))

    base = (
        f1 * WEIGHTS["financial"] +
        f2 * WEIGHTS["action"] +
        f3 * WEIGHTS["sector"] +
        f4 * WEIGHTS["revenue"] +
        f5 * WEIGHTS["credibility"]
    )

    # Mega-order bonus: orders >= 10,000 Cr get a boost
    # Rationale: massive one-time contracts are more
    # market-moving than recurring smaller ones
    value = data.get("financial_value_cr")
    if value and value >= 10000:
        base = min(10.0, base + 0.6)
    elif value and value >= 1000:
        base = min(10.0, base + 0.3)

    if data.get("is_positive") is False or "Penalty" in str(data.get("action_type", "")):
        base = base * 0.4

    return round(base, 2), {
        "financial": f1,
        "action": f2,
        "sector": f3,
        "revenue": f4,
        "credibility": f5
    }
