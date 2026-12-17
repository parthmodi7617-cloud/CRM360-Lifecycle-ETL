import json, re, math
from datetime import datetime
from decimal import Decimal, InvalidOperation
import pandas as pd
from src.config import IDS, COUNTRIES


def parse_date(s):
    for fmt in ("%Y-%m-%d", "%d/%m/%Y", "%d-%b-%Y"):
        try:
            return datetime.strptime(s.strip(), fmt).date()
        except ValueError:
            pass
    raise ValueError("invalid date: " + s)


def email(s):
    s = s.strip().lower()
    if len(s) > 254 or s.count("@") != 1:
        return ""
    local, domain = s.split("@")
    atom = r"[a-z0-9!#$%&'*+/=?^_`{|}~-]+"
    if len(local) > 64 or not re.fullmatch(atom + r"(?:\." + atom + r")*", local):
        return ""
    labels = domain.split(".")
    if len(labels) < 2 or not all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", x) for x in labels):
        return ""
    return s


def amount(s):
    s = s.strip()
    if not re.fullmatch(r"\$?(?:[0-9]+|[0-9]{1,3}(?:,[0-9]{3})+)(?:\.[0-9]{1,2})?", s):
        raise ValueError("invalid amount format")
    try:
        v = Decimal(s.replace("$", "").replace(",", "").strip())
    except InvalidOperation:
        raise ValueError("invalid amount")
    if not v.is_finite() or v < 0:
        raise ValueError("invalid amount")
    result = float(v)
    if not math.isfinite(result):
        raise ValueError("amount exceeds numeric range")
    return result


def phone(s):
    n = re.sub(r"[^0-9]", "", s)
    return (
        ("+" if s.startswith("+") else "") + n
        if 7 <= len(n) <= 15 and not re.search(r"[A-Za-z]", s)
        else ""
    )


def clean(raw, today, cfg):
    tables = {}
    audit = []
    rejects = []
    mapping = {}

    def event(t, r, reason, kind):
        (rejects if kind == "reject" else audit).append(
            dict(
                table=t,
                record_id=r.get(IDS[t], ""),
                reason=reason,
                raw=json.dumps(r, default=str),
                source_row=row_number,
            )
        )

    # Preserve existing customer obligations even when contact channels are missing.
    customer_ids = set()
    for order in raw["orders"].to_dict("records"):
        try:
            start = parse_date(order["order_date"])
            end = parse_date(order["contract_end_date"])
            amount(order["amount"])
            if order["order_id"].strip() and start <= today and end >= start:
                customer_ids.add(order["lead_id"].strip())
        except ValueError:
            pass

    for t, idcol in IDS.items():
        out = []
        seen = set()
        by_email = {}
        indexed = list(enumerate(raw[t].to_dict("records"), 2))
        if t == "leads":
            # Stable source-ID survivor, preserving original row ordinals for lineage.
            indexed.sort(key=lambda pair: (pair[1][idcol].strip(), json.dumps(pair[1], sort_keys=True)))
        for row_number, original in indexed:
            r = {k: str(v).strip() for k, v in original.items()}
            key = r[idcol]
            try:
                if not key:
                    raise ValueError("missing primary key")
                if key in seen:
                    raise ValueError("duplicate primary key")
                if t == "leads":
                    r["created_date"] = parse_date(r["created_date"]).isoformat()
                    if r["created_date"] > today.isoformat():
                        raise ValueError("future creation")
                    for field, fn in [("email", email), ("phone", phone)]:
                        old = r[field]
                        r[field] = fn(old)
                        if not r[field]:
                            event(t, original, "missing or invalid " + field, "audit")
                    if not (r["email"] or r["phone"]):
                        if key not in customer_ids:
                            raise ValueError("no contact method")
                        event(t, original, "customer missing contact channels; manual contact recovery", "audit")
                    r["country"] = COUNTRIES.get(r["country"].lower(), r["country"].title())
                    r["lead_status"] = r["lead_status"].title()
                    if r["lead_status"] not in [
                        "New",
                        "Working",
                        "Qualified",
                        "Converted",
                        "Lost",
                        "Disqualified",
                    ]:
                        raise ValueError("unknown lead status")
                    try:
                        size = int(r["company_size"])
                        assert size > 0
                    except (ValueError, AssertionError):
                        size = None
                        event(t, original, "missing or invalid company size", "audit")
                    r["company_size"] = size
                    if not r["owner"]:
                        event(t, original, "missing owner; assign by lifecycle", "audit")
                    if not r["source"]:
                        r["source"] = "Unknown"
                        event(t, original, "missing source; grouped as Unknown", "audit")
                    if r["email"] and r["email"] in by_email:
                        canonical = by_email[r["email"]]
                        mapping[key] = canonical["lead_id"]
                        seen.add(key)
                        for k, v in r.items():
                            if (
                                k != "lead_id"
                                and canonical[k] in ("", None)
                                and v not in ("", None)
                            ):
                                canonical[k] = v
                        conflicts = [
                            k
                            for k, v in r.items()
                            if k not in ("lead_id", "email")
                            and v not in ("", None)
                            and canonical[k] not in ("", None)
                            and v != canonical[k]
                        ]
                        if conflicts:
                            event(
                                t,
                                original,
                                "duplicate field conflicts: " + ", ".join(conflicts),
                                "audit",
                            )
                        canonical["created_date"] = min(
                            canonical["created_date"], r["created_date"]
                        )
                        if r["lead_status"] == "Disqualified":
                            canonical["lead_status"] = "Disqualified"
                        event(t, original, "merged into " + canonical["lead_id"], "audit")
                        continue
                    mapping[key] = key
                    if r["email"]:
                        by_email[r["email"]] = r
                else:
                    if r["lead_id"] not in mapping:
                        raise ValueError("orphan or rejected parent")
                    r["lead_id"] = mapping[r["lead_id"]]
                    if t == "activities":
                        r["activity_type"] = r["activity_type"].lower()
                        if r["activity_type"] not in cfg["activity_weights"]:
                            raise ValueError("unknown activity type")
                        r["activity_date"] = parse_date(r["activity_date"]).isoformat()
                        if r["activity_date"] > today.isoformat():
                            raise ValueError("future activity")
                    elif t == "opportunities":
                        r["stage"] = r["stage"].title()
                        r["amount"] = amount(r["amount"])
                        r["close_date"] = parse_date(r["close_date"]).isoformat()
                        if r["stage"] not in [
                            "Qualification",
                            "Proposal",
                            "Negotiation",
                            "Closed Won",
                            "Closed Lost",
                        ]:
                            raise ValueError("unknown opportunity stage")
                        if r["stage"].startswith("Closed") and r["close_date"] > today.isoformat():
                            raise ValueError("future closed opportunity")
                    elif t == "orders":
                        r["amount"] = amount(r["amount"])
                        r["order_date"] = parse_date(r["order_date"]).isoformat()
                        r["contract_end_date"] = parse_date(r["contract_end_date"]).isoformat()
                        if (
                            r["order_date"] > today.isoformat()
                            or r["contract_end_date"] < r["order_date"]
                        ):
                            raise ValueError("invalid order chronology")
                    else:
                        r["opened_date"] = parse_date(r["opened_date"]).isoformat()
                        r["status"] = r["status"].title()
                        r["severity"] = r["severity"].title()
                        if (
                            r["opened_date"] > today.isoformat()
                            or r["status"] not in ["Open", "Pending", "Escalated", "Closed"]
                            or r["severity"] not in ["Low", "Medium", "High"]
                        ):
                            raise ValueError("invalid ticket")
                seen.add(key)
                out.append(r)
            except ValueError as e:
                event(t, original, str(e), "reject")
        tables[t] = pd.DataFrame(out, columns=raw[t].columns)
    return (
        tables,
        pd.DataFrame(rejects, columns=["table", "record_id", "reason", "raw", "source_row"]),
        pd.DataFrame(audit, columns=["table", "record_id", "reason", "raw", "source_row"]),
        mapping,
    )
