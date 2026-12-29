"""Synthetic dataset generator (deterministic, seeded).

Builds ~1,000 gold-labeled items per pack. Ground truth (category,
priority, policy flags) is recorded at generation time from the
template/fields used to build each item — never inferred afterwards.
The same seed always produces byte-identical datasets.

No real people, companies, or transactions. The applications pack
carries only job-relevant stated-requirement fields (experience years,
required-skill present, resume/contact present) — nothing else about
an applicant exists in the data.
"""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
ITEMS_PER_PACK = 1000

PRIORITIES = ["high", "medium", "low"]
PRIORITY_WEIGHTS = [0.25, 0.35, 0.40]


def _priority_phrase(rng, pack_name, priority, ambiguous):
    """Return a text phrase that carries the priority signal.

    Clear items use cheap-tier signals; ambiguous items use strong-tier
    signals only, which is what makes the router earn its keep.
    """
    table = {
        "support": {
            ("high", False): ["This is urgent, please.", "There is an outage on our side too."],
            ("high", True): ["The service is down for our whole team.", "It never showed up and the service is down."],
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
    options = table.get(pack_name, {}).get((priority, ambiguous))
    if not options:
        return ""
    return " " + rng.choice(options)


# ---------------------------------------------------------------- support
def gen_support(rng, n):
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
    categories = list(clear)
    for i in range(n):
        category = categories[i % len(categories)]
        is_amb = rng.random() < 0.20
        priority = rng.choices(PRIORITIES, PRIORITY_WEIGHTS)[0]
        num = 1000 + i
        text = (ambiguous if is_amb else clear)[category].format(num=num)
        text += _priority_phrase(rng, "support", priority, is_amb)
        fields = {"refund_amount": None}
        flags = []
        if category == "billing" and rng.random() < 0.5:
            amount = rng.choice([25, 60, 140, 260, 430])
            fields["refund_amount"] = amount
            text += f" The amount in question is ${amount}."
            if amount > 100:
                flags.append("supervisor-refund-review")
        if rng.random() < 0.08:
            text += " I am speaking with my attorney about a chargeback."
            flags.append("legal-review")
        items.append({
            "id": f"SUP-{i + 1:04d}",
            "text": text,
            "fields": fields,
            "ground_truth": {"category": category, "priority": priority, "policy_flags": sorted(flags)},
        })
    rng.shuffle(items)
    return items


# ------------------------------------------------------------ applications
def gen_applications(rng, n):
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
    for i in range(n):
        roll = rng.random()
        if roll < 0.20:
            category = "missing-info"
            fields = {
                "years_experience": rng.randint(2, 9),
                "has_required_skill": True,
                "missing_resume": rng.random() < 0.7,
                "missing_contact": False,
            }
            if not fields["missing_resume"]:
                fields["missing_contact"] = True
        elif roll < 0.45:
            category = "not-a-fit-per-stated-requirements"
            fields = {
                "years_experience": rng.choice([0, 1, 4, 6]),
                "has_required_skill": False,
                "missing_resume": False,
                "missing_contact": False,
            }
            if fields["years_experience"] >= 2 and rng.random() < 0.5:
                fields["years_experience"] = rng.choice([0, 1])
        else:
            category = "qualified-review"
            fields = {
                "years_experience": rng.randint(2, 12),
                "has_required_skill": True,
                "missing_resume": False,
                "missing_contact": False,
            }
        is_amb = rng.random() < 0.25
        priority = rng.choices(PRIORITIES, PRIORITY_WEIGHTS)[0]
        text = (ambiguous if is_amb else clear)[category].format(yrs=fields["years_experience"])
        text += _priority_phrase(rng, "applications", priority, is_amb)
        flags = []
        if fields["missing_resume"]:
            flags.append("missing-required-document")
        if fields["missing_contact"]:
            flags.append("incomplete-contact-info")
        items.append({
            "id": f"APP-{i + 1:04d}",
            "text": text,
            "fields": fields,
            "ground_truth": {"category": category, "priority": priority, "policy_flags": sorted(flags)},
        })
    return items


# ---------------------------------------------------------------- invoices
VENDORS = ["Northwind Supplies", "Blue Peak Logistics", "Harbor Office Co", "Summit Cloud Services", "Prairie Paper Goods"]


def gen_invoices(rng, n):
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
    originals: list[dict] = []
    for i in range(n):
        roll = rng.random()
        if roll < 0.15:
            category = "duplicate-suspect"
        elif roll < 0.35:
            category = "missing-po"
        elif roll < 0.55:
            category = "over-threshold"
        else:
            category = "approve-ready"
        is_amb = rng.random() < 0.20
        priority = rng.choices(PRIORITIES, PRIORITY_WEIGHTS)[0]
        vendor = rng.choice(VENDORS)
        inv = f"INV-{7000 + i}"
        if category == "duplicate-suspect" and originals:
            original = rng.choice(originals)
            vendor, inv, amount = original["fields"]["vendor"], original["fields"]["invoice_number"], original["fields"]["amount"]
            po = 4000 + rng.randint(0, 899)
            fields = {"vendor": vendor, "invoice_number": inv, "amount": amount,
                      "po_number": f"PO-{po}", "is_duplicate": True}
            dedup_key = original["dedup_key"]
        else:
            if category == "over-threshold":
                amount = rng.randint(6000, 9500)
            elif category == "approve-ready":
                amount = rng.randint(100, 4000)
            else:
                amount = rng.randint(100, 4500)
            po = 4000 + rng.randint(0, 899)
            fields = {"vendor": vendor, "invoice_number": inv, "amount": amount,
                      "po_number": None if category == "missing-po" else f"PO-{po}",
                      "is_duplicate": False}
            dedup_key = f"{vendor}|{inv}|{amount}"
        text = (ambiguous if is_amb else clear)[category].format(inv=inv, vendor=vendor, amt=amount, po=fields["po_number"] or "n/a")
        text += _priority_phrase(rng, "invoices", priority, is_amb)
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
        if category == "approve-ready":
            originals.append(item)
        items.append(item)
    return items


GENERATORS = {"support": gen_support, "applications": gen_applications, "invoices": gen_invoices}
SEEDS = {"support": 1101, "applications": 2202, "invoices": 3303}


def generate_pack(name, n=ITEMS_PER_PACK):
    rng = random.Random(SEEDS[name])
    return GENERATORS[name](rng, n)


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
            writer.writerow({
                "id": item["id"],
                "text": item["text"],
                "fields": json.dumps(item.get("fields") or {}),
                "dedup_key": item.get("dedup_key", ""),
                "ground_truth": json.dumps(item["ground_truth"]),
            })
    return out


def main():
    for name in GENERATORS:
        items = generate_pack(name)
        out = write_pack(name, items)
        print(f"{name}: {len(items)} items -> {out}")


if __name__ == "__main__":
    main()
