# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Money in any currency, reported in UGX.

Every money record has currency, exchange_rate (1 for UGX, else that month's Inventory Exchange
Rate, which must exist) and an amount in UGX. The UGX amount follows the draft and is frozen when
the record is submitted: a rate changed later never touches it."""

import frappe
from frappe import _
from frappe.utils import flt, formatdate, getdate, today

UGX = "UGX"


def month_start(day) -> str:
	return str(getdate(day or today()).replace(day=1))


def rate_for(currency: str | None, day) -> float:
	if not currency or currency == UGX:
		return 1.0
	rate = frappe.db.get_value("Inventory Exchange Rate", {"currency": currency, "month": month_start(day)},
		"rate_to_ugx")
	if not rate:
		frappe.throw(_("There is no {0} to UGX rate for {1}. Add it in Inventory Exchange Rate first.").format(
			currency, formatdate(month_start(day), "MMMM yyyy")), title=_("Exchange rate missing"))
	return flt(rate)


def is_frozen(doc) -> bool:
	"""Submitted (and not being submitted right now): its UGX amounts no longer change."""
	return doc.docstatus != 0 and getattr(doc, "_action", None) != "submit"


def apply(doc, amount_field: str, ugx_field: str, date_field: str):
	"""Set exchange_rate and the UGX amount on `doc`, unless they are frozen."""
	doc.ugx_currency = UGX
	if is_frozen(doc):
		return
	doc.currency = doc.currency or UGX
	doc.exchange_rate = rate_for(doc.currency, doc.get(date_field))
	doc.set(ugx_field, flt(flt(doc.get(amount_field)) * doc.exchange_rate, 2))


def check_receipt(doc, ugx_field: str):
	"""A receipt (a mobile money screenshot is fine) above Inventory Settings' limit."""
	limit = flt(frappe.db.get_single_value("Inventory Settings", "receipt_required_above"))
	if flt(doc.get(ugx_field)) > limit and not doc.get("receipt"):
		frappe.throw(_("Attach the receipt: it is required above {0} UGX.").format(frappe.format(limit, "Currency")),
			title=_("Receipt missing"))


def threshold(fieldname: str) -> float:
	return flt(frappe.db.get_single_value("Inventory Settings", fieldname))
