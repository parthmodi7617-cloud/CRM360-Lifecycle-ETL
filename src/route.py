from datetime import date
import pandas as pd


def route(tables, today, c):
    result = []
    for l in tables["leads"].to_dict("records"):
        a, o, p, t = [
            tables[k][tables[k].lead_id == l["lead_id"]]
            for k in ["activities", "orders", "opportunities", "tickets"]
        ]
        age = lambda s: (today - date.fromisoformat(s)).days
        score = min(
            c["score_cap"],
            sum(
                c["activity_weights"][r.activity_type]
                for r in a.itertuples()
                if 0 <= age(r.activity_date) <= c["activity_window_days"]
            ),
        )
        active = o[o.contract_end_date >= today.isoformat()]
        end = min(active.contract_end_date) if len(active) else ""
        days = -age(end) if end else None
        urgent = t[(t.status != "Closed") & ((t.severity == "High") | (t.status == "Escalated"))]
        sales = (
            "Enterprise Sales"
            if pd.notna(l["company_size"]) and l["company_size"] >= c["enterprise_min_employees"]
            else "Inside Sales"
        )
        if len(o):
            if len(urgent):
                stage, team, priority, reason = (
                    "Service",
                    "Service",
                    "P1",
                    f"{len(urgent)} urgent unresolved tickets",
                )
            elif not len(active):
                stage, team, priority, reason = (
                    "Win-back",
                    "Win-back",
                    "P2",
                    "All contracts expired",
                )
            elif days <= c["renewal_days"]:
                stage, team, priority, reason = (
                    "Renewal",
                    "Renewals",
                    "P1" if days <= c["urgent_renewal_days"] else "P2",
                    f"Earliest active contract ends in {days} days",
                )
            elif age(min(o.order_date)) <= c["onboarding_days"]:
                stage, team, priority, reason = (
                    "Onboarding",
                    "Customer Success (Onboarding)",
                    "P2",
                    "Recent first order",
                )
            else:
                stage, team, priority, reason = (
                    "Active Customer",
                    "Account Management",
                    "P3",
                    "Active contract",
                )
        elif l["lead_status"] == "Disqualified":
            stage, team, priority, reason = (
                "Disqualified",
                "Marketing Nurture",
                "P3",
                "Suppress outreach: disqualified",
            )
        elif p.stage.isin(["Qualification", "Proposal", "Negotiation"]).any():
            stage, team, priority, reason = (
                "Opportunity",
                sales,
                ("P1" if p.stage.isin(c["p1_opportunity_stages"]).any() else "P2"),
                "Open opportunity",
            )
        elif l["lead_status"] == "Lost" or (p.stage == "Closed Lost").any():
            stage, team, priority, reason = "Lost", "Reactivation", "P3", "Lost prospect"
        elif age(l["created_date"]) >= c["dormant_days"] and (
            a.empty or age(max(a.activity_date)) > c["dormant_days"]
        ):
            stage, team, priority, reason = "Dormant", "Reactivation", "P3", "No recent activity"
        elif l["lead_status"] == "Qualified" or score >= c["sql_threshold"]:
            stage, team, priority, reason = (
                "SQL",
                sales,
                "P2",
                "Qualified status or score threshold",
            )
        elif score >= c["mql_threshold"]:
            stage, team, priority, reason = "MQL", "Marketing Nurture", "P3", "Engagement threshold"
        else:
            stage, team, priority, reason = (
                "Subscriber",
                "Marketing Nurture",
                "P3",
                "No higher rule matched",
            )
        result.append(
            dict(
                **l,
                lifecycle_stage=stage,
                team=team,
                priority=priority,
                reason=reason
                + f"; score={score}"
                + ("; company size unknown" if pd.isna(l["company_size"]) else "")
                + ("; recover contact details before outreach" if not (l["email"] or l["phone"]) else ""),
                score=score,
                lifetime_value=float(o.amount.sum()),
                renewal_days=days,
                in_renewal_window=days is not None and days <= c["renewal_days"],
                urgent_tickets=len(urgent),
                high_open_tickets=len(t[(t.severity == "High") & (t.status != "Closed")]),
                outreach_allowed=stage != "Disqualified" and bool(l["email"] or l["phone"]),
            )
        )
    return pd.DataFrame(result)
