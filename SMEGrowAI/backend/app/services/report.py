"""Report generation: computed facts -> Gemini wording (with guardrails) or a template fallback."""
import json
import re

from flask import current_app

ACTIONS = {
    "revenue_trend": "Look at what changed over the last quarter: prices, foot traffic, promotions or stock availability.",
    "revenue_drop": "Look at what changed since last month: prices, foot traffic, promotions or stock availability.",
    "below_usual_level": "Compare recent months with your usual months to find where sales are being lost.",
    "latest_month_drop": "Check what was different about the latest month: opening days, stock-outs, staffing or local events.",
    "margin_squeeze": "Review supplier prices and discounts, and find which costs grew fastest.",
    "margin_below_usual": "Review supplier prices and discounts, and find which costs grew fastest.",
    "thin_margin": "Look for costs you can reduce, or prices you can safely raise.",
    "customer_decline": "Re-engage past customers with offers, reminders or a simple loyalty scheme.",
    "unstable_revenue": "Look for what drives the swings, such as stock-outs, events or staffing, and plan for them.",
    "loss_month": "Find the cause of the loss-making month and set a cost limit for the coming months.",
    "target_gap": "Check whether the monthly target fits your normal seasonal pattern, and plan actions to close the gap.",
}
DEFAULT_ACTION = "Keep recording every month so the system can track your progress."


def money(v):
    return f"{v:,.0f}"


def build_facts(a):
    """Everything the report may mention. No business name or email: nothing identifying leaves the server."""
    k = a["kpis"]
    actions = list(dict.fromkeys(ACTIONS[r["code"]] for r in a["risks"] if r["code"] in ACTIONS))
    facts = {
        "latest_month": k["month"],
        "months_of_history": a["months_of_history"],
        "latest_month_figures": {"revenue": money(k["revenue"]), "expenses": money(k["expenses"]),
                                 "profit": money(k["profit"]), "customers": money(k["customers"])},
        "last_3_months": {"average_revenue": money(k["avg_revenue_3m"]),
                          "profit_margin": f"{k['margin_3m']:.1%}" if k["margin_3m"] is not None else None},
        "risks": [{"severity": r["severity"], "message": r["message"]} for r in a["risks"]],
        "suggested_actions": actions or [DEFAULT_ACTION],
        "notes": [a[x] for x in ("notice", "gap_notice") if a.get(x)],
    }
    if a.get("growth"):
        g = a["growth"]
        facts["outlook"] = {
            "most_likely": g["label"], "confidence": g["confidence"],
            "likelihoods": {c: f"{p:.0%}" for c, p in g["probabilities"].items()},
            "patterns_seen": [{"pattern": r["text"], "points": "toward" if r["supports_prediction"] else "against"}
                              for r in g["reasons"]],
        }
        facts["forecast"] = [{"month": f["month"], "expected": money(f["expected"]),
                              "likely_range": f"{money(f['low'])} to {money(f['high'])}"} for f in a["forecast"]]
    if a.get("target"):
        t = a["target"]
        facts["target"] = {"monthly_target": money(t["target_monthly_revenue"]),
                           "average_last_3_months": money(t["avg_last_3_months"]),
                           "achievement": f"{t['achievement']:.0%}", "status": t["status"].replace("_", " ")}
    return facts


def template_report(facts, heading):
    fig, l3 = facts["latest_month_figures"], facts["last_3_months"]
    L = [heading, "", "## Summary"]
    summary = (f"In {facts['latest_month']} your revenue was {fig['revenue']} and expenses were {fig['expenses']}, "
               f"leaving a profit of {fig['profit']}. Over the last 3 months your average revenue was {l3['average_revenue']}")
    summary += f" with a profit margin of {l3['profit_margin']}." if l3["profit_margin"] else "."
    L.append(summary)
    if "target" in facts:
        t = facts["target"]
        L.append(f"Your average revenue is {t['achievement']} of your monthly target of {t['monthly_target']} ({t['status']}).")
    L += ["", "## Outlook"]
    if "outlook" in facts:
        o = facts["outlook"]
        L.append(f"The most likely outcome for the next quarter is **{o['most_likely']}** (confidence: {o['confidence']}). "
                 "Likelihoods: " + ", ".join(f"{c} {p}" for c, p in o["likelihoods"].items()) + ".")
        L += ["", "## What is driving this"]
        L += [f"- {p['pattern']} (points {p['points']} this outlook)" for p in o["patterns_seen"]]
        L += ["", "## Forecast"]
        L += [f"- {f['month']}: about {f['expected']} (likely range {f['likely_range']})" for f in facts["forecast"]]
    else:
        L.append(f"You have {facts['months_of_history']} months of records. Personalised predictions and forecasts "
                 "unlock after 6 months, so keep adding monthly data.")
    L += ["", "## Watch-outs"]
    L += [f"- ({r['severity']}) {r['message']}" for r in facts["risks"]] or ["- Nothing needs attention right now."]
    L += ["", "## Suggested next steps"] + [f"- {a}" for a in facts["suggested_actions"]]
    if facts["notes"]:
        L += ["", "_Notes: " + " ".join(facts["notes"]) + "_"]
    return "\n".join(L)


PROMPT = """You are writing a short, friendly monthly report for the owner of a small business.
Rules:
- Use ONLY the facts in the JSON below. Copy every number exactly as written. Never calculate, estimate or invent a number, name or event.
- Plain language. No jargon, no formulas. Do not mention models, SHAP or machine learning.
- The outlook is a likelihood, not a certainty. State the confidence.
- Describe the patterns as things that have usually come before the predicted outcome in similar businesses. Never say they cause it.
- Only suggest actions from "suggested_actions". You may rephrase them.
- Use exactly these Markdown sections: ## Summary, ## Outlook, ## What is driving this, ## Forecast, ## Watch-outs, ## Suggested next steps.
- If a section has no facts, write one short sentence saying so. About 250 words in total.

FACTS:
{facts}"""

NUM = re.compile(r"\d+(?:\.\d+)?")


def numbers_ok(text, facts_json):
    """Reject output containing any number that is not in the facts (small counts like '3 months' are fine)."""
    allowed = set(NUM.findall(facts_json.replace(",", "")))
    for n in NUM.findall(text.replace(",", "")):
        if n in allowed or (n.isdigit() and int(n) <= 12):
            continue
        return False
    return True


def gemini_text(facts_json):
    key = current_app.config.get("GEMINI_API_KEY")
    if not key or key.startswith("add-later"):
        raise RuntimeError("no Gemini API key configured")
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=20000))   # 20 s
    resp = client.models.generate_content(
        model=current_app.config["GEMINI_MODEL"],
        contents=PROMPT.format(facts=facts_json),
        config=types.GenerateContentConfig(temperature=0.3, max_output_tokens=2000),
    )
    return resp.text


def generate_report(analysis, business_name):
    facts = build_facts(analysis)
    facts_json = json.dumps(facts, ensure_ascii=False)
    heading = f"# Business report: {business_name} ({facts['latest_month']})"
    try:
        text = gemini_text(facts_json)
        if not text or not numbers_ok(text, facts_json):
            raise ValueError("Gemini output failed the number check")
        return f"{heading}\n\n{text.strip()}", "gemini"
    except Exception as e:                                   # any failure -> deterministic template
        current_app.logger.warning("Gemini report fell back to template: %s", e)
        return template_report(facts, heading), "template"