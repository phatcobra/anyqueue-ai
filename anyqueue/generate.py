"""Render fictional queue records from fixed, inspectable scenario tables.

Each table freezes the template choices and fields of the original public
fixture set. Labels come from the scenario and policy conditions, never the
classifier. A partial batch is a prefix of that table. Larger batches repeat
the scenarios with fresh identifiers and batch-local invoice references.
"""

from __future__ import annotations

import csv
import json
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ITEMS_PER_PACK = 1000

SCENARIOS = Path(__file__).with_name("scenarios")


def _scenarios(name: str, n: int):
    """Yield a scenario and a cycle number for stable, bounded fixture IDs."""
    with (SCENARIOS / f"{name}.csv").open(encoding="utf-8", newline="") as source:
        rows = list(csv.DictReader(source))
    if len(rows) != ITEMS_PER_PACK:
        raise ValueError(f"unexpected scenario count for {name}")
    for i in range(n):
        cycle, index = divmod(i, len(rows))
        yield rows[index], cycle


def _priority_phrase(row, pack_name):
    """Return a text phrase that carries the priority signal.

    Clear items use cheap-tier signals; ambiguous items use strong-tier
    signals only, which is what makes the router earn its keep.
    """
    table = {
        "support": {
            ("high", False): ["This is urgent, please.", "There is an outage on our side too."],
            ("high", True): [
                "The service is down for our whole team.",
                "It never showed up and the service is down.",
            ],
            ("medium", False): ["Please look this week.", "I am frustrated but it can wait a day."],
            ("medium", True): ["I need this by friday.", "Please fix it before my trip."],
        },
        "applications": {
            ("high", False): ["I am available to start immediately."],
            ("high", True): ["I can start monday if helpful."],
            ("medium", False): ["I am available in two weeks."],
            ("medium", True): ["My notice period is two weeks."],
        },
        "invoices": {
            ("high", False): ["This invoice is overdue.", "Final notice on this bill."],
            ("high", True): ["Service will be suspended if this slips.", "Late fees accruing on this one."],
            ("medium", False): ["This is due this week.", "Sending a reminder about this bill."],
            ("medium", True): ["This is due by friday."],
        },
    }
    if row["priority"] == "low":
        return ""
    options = table[pack_name][row["priority"], row["wording"] == "ambiguous"]
    return " " + options[int(row["phrase"])]


# ---------------------------------------------------------------- support
def gen_support(n):
    clear = {
        "billing": "My credit card was charged the wrong amount. The invoice and payment price do not match, and billing should review it for order #{num}. Contact me at sam{num}@example.com.",
        "technical": "The app gives an error and then a crash when I open reports. It won't load, the login fails, and support said it is a bug with a 500 response.",
        "account": "I need to change my password and the email address on my profile and turn on two-factor. Please also update my name spelling.",
        "shipping": "My package delivery tracking has not moved. The shipment arrived at the courier depot, but the package itself is not here.",
    }
    ambiguous = {
        "billing": "There is an overcharged amount on my statement and I want to dispute the charge and get my money back.",
        "technical": "I get a blank screen with a spinning wheel, the page times out, and the sync never finishes.",
        "account": "Please merge two accounts under my name and change the email on file, or deactivate my account if that is easier.",
        "shipping": "My order never showed up, it seems stuck in transit, and there may be a wrong address on the label.",
    }
    items = []
    for row, cycle in _scenarios("support", n):
        category, priority = row["category"], row["priority"]
        number = int(row["sequence"]) + cycle * ITEMS_PER_PACK
        template = ambiguous if row["wording"] == "ambiguous" else clear
        text = template[category].format(num=999 + number)
        text += _priority_phrase(row, "support")
        amount = int(row["refund"]) if row["refund"] else None
        fields = {"refund_amount": amount}
        flags = []
        if amount is not None:
            text += f" The amount in question is ${amount}."
            if amount > 100:
                flags.append("supervisor-refund-review")
        if row["legal"] == "1":
            text += " I am speaking with my attorney about a chargeback."
            flags.append("legal-review")
        items.append(
            {
                "id": f"SUP-{number:04d}",
                "text": text,
                "fields": fields,
                "ground_truth": {"category": category, "priority": priority, "policy_flags": sorted(flags)},
            }
        )
    return items


# ------------------------------------------------------------ applications
def gen_applications(n):
    clear = {
        "qualified-review": "I have {yrs} years of experience in this kind of role, I have the required skill from the posting, I am certified, and my resume attached shows I meet the requirements.",
        "missing-info": "I forgot to attach my file and will send my resume shortly — sorry, my resume to follow today.",
        "not-a-fit-per-stated-requirements": "Honestly I have no experience in this area, I don't have the required skill, and my background is a different field.",
    }
    ambiguous = {
        "qualified-review": "Applying for the opening — my track record and hands-on experience on similar teams are in the attached documents.",
        "missing-info": "Sending separately the document I left off my application; apologies for the extra email.",
        "not-a-fit-per-stated-requirements": "I have never worked in this industry and come from an entirely unrelated background, but I am enthusiastic.",
    }
    items = []
    for i, (row, _) in enumerate(_scenarios("applications", n)):
        category, priority = row["category"], row["priority"]
        fields = {
            "years_experience": int(row["years"]),
            "has_required_skill": row["skill"] == "1",
            "missing_resume": row["missing_resume"] == "1",
            "missing_contact": row["missing_contact"] == "1",
        }
        template = ambiguous if row["wording"] == "ambiguous" else clear
        text = template[category].format(yrs=fields["years_experience"])
        text += _priority_phrase(row, "applications")
        flags = []
        if fields["missing_resume"]:
            flags.append("missing-required-document")
        if fields["missing_contact"]:
            flags.append("incomplete-contact-info")
        items.append(
            {
                "id": f"APP-{i + 1:04d}",
                "text": text,
                "fields": fields,
                "ground_truth": {"category": category, "priority": priority, "policy_flags": sorted(flags)},
            }
        )
    return items


# ---------------------------------------------------------------- invoices
def gen_invoices(n):
    clear = {
        "approve-ready": "Invoice {inv} from {vendor} for ${amt}. Purchase order attached (PO-{po}), first submission, ready for payment, net 30 terms.",
        "missing-po": "Invoice {inv} from {vendor} for ${amt}. No purchase order was issued for this, there is no po number on file, so it arrived without a po.",
        "duplicate-suspect": "Invoice {inv} from {vendor} for ${amt}. This is a duplicate — a second copy of the same invoice again, submitted twice by mistake.",
        "over-threshold": "Invoice {inv} from {vendor} for ${amt}. This large payment requires executive approval; it is a big invoice over threshold for our team.",
    }
    ambiguous = {
        "approve-ready": "Invoice {inv} from {vendor} for ${amt}. Three-way match complete, goods received and confirmed, po on file — please schedule.",
        "missing-po": "Invoice {inv} from {vendor} for ${amt}. We cannot locate a purchase order and there is no matching po in the system for this bill.",
        "duplicate-suspect": "Invoice {inv} from {vendor} for ${amt}. Resending the invoice as requested; I believe you already paid this last month.",
        "over-threshold": "Invoice {inv} from {vendor} for ${amt}. This five-figure amount exceeds the approval limit and sits above the spending cap.",
    }
    items = []
    for i, (row, cycle) in enumerate(_scenarios("invoices", n)):
        category, priority = row["category"], row["priority"]
        vendor, amount = row["vendor"], int(row["amount"])
        number = int(row["invoice"]) + cycle * ITEMS_PER_PACK
        inv = f"INV-{number}"
        fields = {
            "vendor": vendor,
            "invoice_number": inv,
            "amount": amount,
            "po_number": row["po"] or None,
            "is_duplicate": number != 7000 + i,
        }
        dedup_key = f"{vendor}|{inv}|{amount}"
        template = ambiguous if row["wording"] == "ambiguous" else clear
        text = template[category].format(inv=inv, vendor=vendor, amt=amount, po=fields["po_number"] or "n/a")
        text += _priority_phrase(row, "invoices")
        flags = []
        if fields["po_number"] is None:
            flags.append("missing-po")
        if fields["is_duplicate"]:
            flags.append("duplicate-payment-risk")
        if amount > 5000:
            flags.append("over-threshold-approval")
        item = {
            "id": f"INQ-{i + 1:04d}",
            "text": text,
            "fields": fields,
            "dedup_key": dedup_key,
            "ground_truth": {"category": category, "priority": priority, "policy_flags": sorted(flags)},
        }
        items.append(item)
    return items


GENERATORS = {"support": gen_support, "applications": gen_applications, "invoices": gen_invoices}


def generate_pack(name, n=ITEMS_PER_PACK):
    return GENERATORS[name](n)


def write_pack(name, items, data_dir=None):
    base = Path(data_dir) if data_dir else DATA_DIR
    out = base / name
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "items.jsonl", "w", encoding="utf-8") as fh:
        for item in items:
            fh.write(json.dumps(item, sort_keys=True) + "\n")
    with open(out / "items.csv", "w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=["id", "text", "fields", "dedup_key", "ground_truth"])
        writer.writeheader()
        for item in items:
            writer.writerow(
                {
                    "id": item["id"],
                    "text": item["text"],
                    "fields": json.dumps(item.get("fields") or {}),
                    "dedup_key": item.get("dedup_key", ""),
                    "ground_truth": json.dumps(item["ground_truth"]),
                }
            )
    return out


def main():
    for name in GENERATORS:
        items = generate_pack(name)
        out = write_pack(name, items)
        print(f"{name}: {len(items)} items -> {out}")


if __name__ == "__main__":
    main()
