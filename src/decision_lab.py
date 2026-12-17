"""Read-only operational decision support; never changes official queue ownership."""

import pandas as pd
from datetime import timedelta
from src.pipeline import route

ACTIONS = {
    "Service": "Resolve urgent support issue before commercial outreach",
    "Renewal": "Confirm renewal owner and contact customer",
    "Win-back": "Investigate lapse and assess recovery",
    "Onboarding": "Confirm implementation milestones",
    "Active Customer": "Review adoption and account health",
    "Opportunity": "Agree next sales milestone",
    "SQL": "Arrange qualification call",
    "MQL": "Send relevant educational content",
    "Subscriber": "Monitor engagement with consent",
    "Dormant": "Review consent before reactivation",
    "Lost": "Review loss reason before reactivation",
    "Disqualified": "Suppress outreach; review only",
}


def decisions(tables, today, cfg, baseline=None):
    d = route(tables, today, cfg) if baseline is None else baseline
    rows = []
    for r in d.itertuples():
        orders = tables["orders"]
        orders = orders[orders.lead_id == r.lead_id]
        active = orders[orders.contract_end_date >= today.isoformat()]
        expiring = active[
            active.contract_end_date <= (today + timedelta(days=cfg["renewal_days"])).isoformat()
        ]
        tickets = tables["tickets"]
        tickets = tickets[(tickets.lead_id == r.lead_id) & (tickets.status != "Closed")]
        urgent = tickets[(tickets.severity == "High") | (tickets.status == "Escalated")]
        conflict = bool(len(urgent) and len(expiring) and len(orders))
        action = ACTIONS[r.lifecycle_stage]
        if not r.outreach_allowed and r.lifecycle_stage != "Disqualified":
            action = "Recover contact details internally; " + ("resolve support issue internally" if r.lifecycle_stage == "Service" else "review account obligations")
        if conflict:
            action += "; notify Renewals internally without changing owner"
        rows.append(
            dict(
                lead_id=r.lead_id,
                stage=r.lifecycle_stage,
                team=r.team,
                priority=r.priority,
                action=action,
                reason=r.reason,
                urgent_ticket_count=len(urgent),
                expiring_contracts=len(expiring),
                earliest_active_expiry=min(active.contract_end_date) if len(active) else "",
                historical_value=float(r.lifetime_value),
                expiring_order_value=float(expiring.amount.sum()),
                service_renewal_conflict=conflict,
                renewal_signal_hidden=bool(len(expiring) and not r.in_renewal_window),
            )
        )
    return pd.DataFrame(rows)


def horizon(tables, today, cfg, days=30):
    """No new events scenario, not a prediction; future known opportunity dates stay unchanged."""
    before = route(tables, today, cfg)
    after = route(tables, today + timedelta(days=days), cfg)
    cols = ["lead_id", "lifecycle_stage", "team", "priority"]
    result = before[cols].merge(
        after[cols], on="lead_id", suffixes=("_now", "_later"), validate="one_to_one"
    )
    return result[
        (result.lifecycle_stage_now != result.lifecycle_stage_later)
        | (result.team_now != result.team_later)
        | (result.priority_now != result.priority_later)
    ]
