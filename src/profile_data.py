from pathlib import Path
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data" / "raw"
AS_OF_DATE = pd.Timestamp("2026-11-16")
PRIMARY_KEYS = {
    "leads": "lead_id",
    "activities": "activity_id",
    "opportunities": "opp_id",
    "orders": "order_id",
    "tickets": "ticket_id",
}


def main():
    datasets = {
        name: pd.read_csv(DATA_DIR / f"{name}.csv", dtype=str, keep_default_na=False)
        for name in PRIMARY_KEYS
    }
    lead_ids = set(datasets["leads"]["lead_id"].str.strip()) - {""}
    print("CRM LIFECYCLE ETL - DATA QUALITY REPORT")
    print(f"Reference date: {AS_OF_DATE.date()}")
    for name, df in datasets.items():
        print(f"\n=== {name}.csv ===")
        print(f"Rows: {len(df)}, columns: {len(df.columns)}")
        print(f"Exact duplicate rows: {df.duplicated().sum()}")
        print(
            f"Duplicate ID rows beyond first: {df[PRIMARY_KEYS[name]].str.strip().duplicated().sum()}"
        )
        print("Missing values:")
        print(df.apply(lambda col: col.str.strip().eq("").sum()).to_string())
        if name != "leads":
            print(f"Orphan records: {(~df.lead_id.str.strip().isin(lead_ids)).sum()}")
    leads = datasets["leads"]
    emails = leads.email.str.strip().str.lower()
    valid = emails.str.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", na=False)
    print("\n=== EMAIL QUALITY ===")
    print(f'Missing emails: {emails.eq("").sum()}')
    print(f'Invalid non-empty emails: {((emails != "") & ~valid).sum()}')
    print(f"Duplicate valid email rows beyond first: {emails[valid].duplicated().sum()}")
    for name, fields in {
        "leads": ["country", "lead_status", "source", "company_size"],
        "activities": ["activity_type"],
        "opportunities": ["stage"],
        "tickets": ["status", "severity"],
    }.items():
        for field in fields:
            print(f"\n=== {name}.{field} ===")
            print(datasets[name][field].value_counts().to_string())
    print("\nDATA PROFILING COMPLETED SUCCESSFULLY.")


if __name__ == "__main__":
    main()
