# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Checks and clean-ups shared by the inventory records."""

import re

import frappe
from frappe import _


def clean(value) -> str | None:
	"""Trimmed text, or None for blank, so many blanks fit under a unique index."""
	value = (value or "").strip()
	return value or None


def items_text(n: int) -> str:
	""""1 item" / "3 items"."""
	return _("1 item") if int(n) == 1 else _("{0} items").format(n)


def luhn_ok(digits: str) -> bool:
	total = 0
	for i, ch in enumerate(reversed(digits)):
		n = int(ch)
		if i % 2:
			n *= 2
			if n > 9:
				n -= 9
		total += n
	return total % 10 == 0


def check_imei(value: str | None, label: str):
	if not value:
		return
	if not re.fullmatch(r"\d{15}", value):
		frappe.throw(_("{0} must be exactly 15 digits.").format(label), title=_("Invalid IMEI"))
	if not luhn_ok(value):
		frappe.throw(_("{0} {1} is not a valid IMEI (check digit fails).").format(label, value), title=_("Invalid IMEI"))


UGANDA = "256"


def normalise_number(raw: str | None, network: str | None = None) -> str:
	"""A phone number in international form: "0772 123 456" -> "+256772123456".

	Local numbers are Ugandan (0XXXXXXXXX or XXXXXXXXX), except a 0… number on the UK network,
	which becomes +44…. Anything already international (+… or 00…) is kept."""
	s = re.sub(r"[\s\-().]", "", raw or "")
	if s.startswith("00"):
		s = "+" + s[2:]
	if s.startswith("+"):
		digits = s[1:]
	elif network == "UK" and s.startswith("0"):
		digits = "44" + s[1:]
	elif s.startswith(UGANDA) and len(s) == 12:
		digits = s
	elif s.startswith("0") and len(s) == 10:
		digits = UGANDA + s[1:]
	elif len(s) == 9 and not s.startswith("0"):
		digits = UGANDA + s
	else:
		digits = ""
	if not digits.isdigit() or not 8 <= len(digits) <= 15 or (digits.startswith(UGANDA) and len(digits) != 12):
		frappe.throw(
			_("{0} is not a phone number we recognise. Use 0772123456 or +256772123456.").format(raw or '""'),
			title=_("Invalid number"),
		)
	return "+" + digits


def looks_like_id_number(value: str | None) -> bool:
	"""True for a national ID (NIN, e.g. CM12345678ABCD) or any long run of digits."""
	value = (value or "").strip().upper()
	return bool(re.search(r"\d{5,}", value) or re.fullmatch(r"C[MF][0-9A-Z]{12}", value.replace(" ", "")))
