import re

RULES = (
    ("Upfront payment", r"\b(?:upfront (?:payment|fee)|(?:pay|send|deposit)\s+(?:us\s+)?(?:a\s+|the\s+)?(?:fee|deposit)|(?:registration|application|training|equipment|processing) fee)\b",
     "Verify any fee directly with the employer before paying."),
    ("Unusually high pay", r"(?:(?:\$\s*|USD\s*)(?:[2-9]\d{2}|\d{4,})(?:\.\d+)?\s*(?:/|per\s+|an\s+)(?:hr|hour)\b|\b(?:no experience|no qualifications)\b.{0,110}\b(?:guaranteed income|six figures)\b)",
     "Compare pay with similar jobs in the same industry, location and currency."),
    ("Sensitive information request", r"\b(?:send|provide|submit|share|enter|upload|require(?:d|s)?)\b.{0,100}\b(?:bank (?:account|details)|social security|ssn|id number|passport|password|one.time (?:code|pin))\b",
     "Confirm who is requesting the information and why before sharing it."),
    ("Email domain to verify", r"\b[\w.+-]+@(?:gmail\.com|yahoo\.com|outlook\.com|hotmail\.com|proton\.me|mailinator\.com)\b",
     "Check whether the contact address appears on the employer’s official website."),
    ("Pressure to apply", r"\b(?:apply immediately|act now|limited spots|respond immediately|apply (?:today|now) or|within \d+ hours|urgent hiring)\b",
     "Take time to verify the vacancy before responding."),
)


def detect(text):
    flags = [
        {"title": title, "advice": advice}
        for title, pattern, advice in RULES
        if re.search(pattern, text, re.IGNORECASE | re.DOTALL)
    ]
    if len(re.findall(r"\b\w+\b", text)) < 45:
        flags.append({"title": "Limited job detail", "advice": "Ask for written duties, qualifications and employment terms."})
    return flags
