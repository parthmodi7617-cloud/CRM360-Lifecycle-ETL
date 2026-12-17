from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


IDS = {
    "leads": "lead_id",
    "activities": "activity_id",
    "opportunities": "opp_id",
    "orders": "order_id",
    "tickets": "ticket_id",
}


TEAMS = [
    "Inside Sales",
    "Enterprise Sales",
    "Customer Success (Onboarding)",
    "Service",
    "Renewals",
    "Win-back",
    "Account Management",
    "Marketing Nurture",
    "Reactivation",
]


COUNTRIES = {
    "in": "India",
    "india": "India",
    "us": "United States",
    "usa": "United States",
    "united states": "United States",
    "uk": "United Kingdom",
    "united kingdom": "United Kingdom",
    "germany": "Germany",
    "uae": "United Arab Emirates",
    "united arab emirates": "United Arab Emirates",
}
