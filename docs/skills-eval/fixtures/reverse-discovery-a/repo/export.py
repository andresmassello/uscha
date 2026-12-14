"""The nightly export: the total of the open invoices, in cents."""
from billing import INVOICES


def export_total():
    return sum(i["amount_cents"] for i in INVOICES.values() if i["status"] == "open")
