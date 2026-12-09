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
UK = "44"
COUNTRY_CODES = {"UK": UK, "Uganda": UGANDA}
EXAMPLES = "07700 900123 or +447700900123 (UK), 0772 123456 or +256772123456 (Uganda)"


def network_code(network: str | None) -> str | None:
	"""The calling code of a Mobile Network's country (44 for EE, 256 for MTN), if known."""
	if not network or not frappe.db.exists("DocType", "Mobile Network"):
		return None
	return COUNTRY_CODES.get(frappe.db.get_value("Mobile Network", network, "country") or "")


def default_code() -> str:
	"""Inventory Settings' default country code for numbers written with a leading 0 (+44 unless set)."""
	value = frappe.db.get_single_value("Inventory Settings", "default_country_code") or "+44"
	return re.sub(r"\D", "", value) or UK


def normalise_number(raw: str | None, network: str | None = None) -> str:
	"""A phone number in E.164 form ("+447700900123", "+256772123456").

	Kept as is: +… or 00…. "447…" and "256…" (country code without +) get the +. A leading 0 takes the
	line's network country (MTN/Airtel: Uganda, EE/O2/…: UK), else Inventory Settings'
	default_country_code (+44). Nine digits without the 0 are Ugandan (772123456); ten starting 7 are UK."""
	s = re.sub(r"[\s\-().]", "", raw or "")
	if s.startswith("00"):
		s = "+" + s[2:]
	code = network_code(network)
	if s.startswith("+"):
		digits = s[1:]
	elif s.startswith("0"):
		digits = (code or default_code()) + s[1:]
	elif s.startswith(UK + "7") and len(s) == 12:
		digits = s
	elif s.startswith(UGANDA) and len(s) == 12:
		digits = s
	elif len(s) == 9 and s[:1] == "7":
		digits = (code or UGANDA) + s
	elif len(s) == 10 and s[:1] == "7":
		digits = (code or UK) + s
	else:
		digits = ""
	bad = (not digits.isdigit() or not 8 <= len(digits) <= 15 or digits.startswith("0")
		or (digits.startswith(UGANDA) and len(digits) != 12) or (digits.startswith(UK) and not 11 <= len(digits) <= 12))
	if bad:
		frappe.throw(_("{0} is not a phone number we recognise. Use {1}.").format(raw or '""', EXAMPLES),
			title=_("Invalid number"))
	return "+" + digits


def number_candidates(raw: str | None) -> list[str]:
	"""Every E.164 form `raw` could be when no network is known (a typed search, an account's line):
	the default country first, then Uganda and the UK for a leading 0."""
	s = re.sub(r"[\s\-().]", "", raw or "")
	out = []
	for code in (None, UGANDA, UK) if s.startswith("0") else (None,):
		try:
			out.append("+" + code + s[1:] if code else normalise_number(raw))
		except frappe.ValidationError:
			frappe.clear_messages()
	return [n for i, n in enumerate(out) if n not in out[:i] and re.fullmatch(r"\+\d{8,15}", n)]


def looks_like_id_number(value: str | None) -> bool:
	"""True for a national ID (NIN, e.g. CM12345678ABCD) or any long run of digits."""
	value = (value or "").strip().upper()
	return bool(re.search(r"\d{5,}", value) or re.fullmatch(r"C[MF][0-9A-Z]{12}", value.replace(" ", "")))
