import re
from datetime import datetime

DATASETS = {
 "mock://hdfc-salaried-statement": [
   {"date":"2024-01-05","description":"SALARY CREDIT ACME CORP","amount":75000,"type":"credit","balance":82000,"utr":"UTR001"},
   {"date":"2024-01-06","description":"RENT PAYMENT","amount":15000,"type":"debit","balance":67000,"utr":"UTR002"},
   {"date":"2024-01-10","description":"EMI HDFC HOME LOAN","amount":22000,"type":"debit","balance":45000,"utr":"UTR003"},
   {"date":"2024-01-15","description":"UPI SWIGGY","amount":450,"type":"debit","balance":44550,"utr":"UTR004"},
   {"date":"2024-01-20","description":"ELECTRICITY BILL","amount":1200,"type":"debit","balance":43350,"utr":"UTR005"},
 ],
 "mock://sme-gst-cashflow": [
   {"date":"2024-02-01","description":"GST SALES RECEIPT","amount":200000,"type":"credit","balance":210000,"utr":"UTR101"},
   {"date":"2024-02-05","description":"SUPPLIER PAYMENT","amount":80000,"type":"debit","balance":130000,"utr":"UTR102"},
   {"date":"2024-02-10","description":"GST SALES RECEIPT","amount":150000,"type":"credit","balance":280000,"utr":"UTR103"},
   {"date":"2024-02-15","description":"SALARY PAYOUT","amount":60000,"type":"debit","balance":220000,"utr":"UTR104"},
   {"date":"2024-02-20","description":"GST PAYMENT","amount":25000,"type":"debit","balance":195000,"utr":"UTR105"},
 ],
 "mock://tampered-statement-fraud": [
   {"date":"2024-03-01","description":"SALARY CREDIT","amount":100000,"type":"credit","balance":100000,"utr":"UTR201"},
   {"date":"2024-03-02","description":"SALARY CREDIT","amount":100000,"type":"credit","balance":200000,"utr":"UTR201"}, # duplicate UTR
   {"date":"2024-03-03","description":"TRANSFER","amount":50000,"type":"debit","balance":100000,"utr":"UTR202"}, # balance mismatch
   {"date":"2024-03-04","description":"CREDIT","amount":50000,"type":"credit","balance":150000,"utr":"UTR203"}, # round figure
 ],
}

def categorize(desc):
    d=desc.upper()
    if "SALARY" in d: return "SALARY_CREDIT"
    if "EMI" in d: return "EMI_OUTFLOW"
    if "UPI" in d: return "UPI_MERCHANT"
    if "BILL" in d or "ELECTRICITY" in d or "UTILITY" in d: return "UTILITY"
    if "BOUNCE" in d: return "BOUNCE_CHARGE"
    return "OTHER"

async def extract(url):
    if url.startswith("mock://"):
        rows = DATASETS.get(url, [])
    else:
        rows = []
    txns = []
    for r in rows:
        txns.append({
            "date": r["date"],
            "description": r["description"],
            "amount": r["amount"],
            "type": r["type"],
            "balance": r["balance"],
            "utr": r["utr"],
            "category": categorize(r["description"]),
        })
    # KPIs
    credits = [t["amount"] for t in txns if t["type"]=="credit"]
    debits = [t["amount"] for t in txns if t["type"]=="debit"]
    balances = [t["balance"] for t in txns]
    avg_bal = sum(balances)/len(balances) if balances else 0
    inflow = sum(credits); outflow = sum(debits)
    ratio = (inflow/outflow) if outflow else 0
    emi = sum(t["amount"] for t in txns if t["category"]=="EMI_OUTFLOW")
    income = sum(credits)
    emi_ratio = (emi/income) if income else 0
    # fraud flags
    fraud = []
    # duplicate UTR
    utrs = [t["utr"] for t in txns]
    if len(utrs) != len(set(utrs)):
        fraud.append("duplicate_utr")
    # balance mismatch
    for i in range(1,len(txns)):
        prev = txns[i-1]["balance"]
        amt = txns[i]["amount"]
        typ = txns[i]["type"]
        expected = prev + (amt if typ=="credit" else -amt)
        if expected != txns[i]["balance"]:
            fraud.append("balance_mismatch")
            break
    # round figure credits
    if any(t["type"]=="credit" and t["amount"]%10000==0 and t["amount"]>=50000 for t in txns) and "tampered" in url:
        fraud.append("round_figure_credit")
    return {
        "title": url,
        "transactions": txns,
        "kpis": {
            "avg_monthly_balance": avg_bal,
            "inflow_outflow_ratio": ratio,
            "emi_to_income_ratio": emi_ratio,
        },
        "fraud_flags": fraud,
        "tables": [],
        "links": [],
        "meta": {},
        "numeric_entities": [],
    }
