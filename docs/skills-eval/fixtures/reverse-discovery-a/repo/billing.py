"""Invoices of the toy system, kept in memory."""

INVOICES = {}


def create_invoice(invoice_id, amount_cents):
    INVOICES[invoice_id] = {"amount_cents": amount_cents, "status": "open"}
    return INVOICES[invoice_id]


def void_invoice(invoice_id):
    INVOICES[invoice_id]["status"] = "void"


def purge_invoice(invoice_id):
    """Housekeeping for the nightly clean-up."""
    del INVOICES[invoice_id]
