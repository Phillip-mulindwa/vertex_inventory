# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document


class InventorySettings(Document):
	def validate(self):
		if (self.purchase_approval_threshold or 0) < 0:
			frappe.throw(_("The purchase approval threshold cannot be negative."))
		if (self.inactive_line_warning_days or 0) < 0:
			frappe.throw(_("Inactive line warning days cannot be negative."))


def default_currency() -> str | None:
	return frappe.db.get_single_value("Inventory Settings", "default_currency") or "UGX"


class SettingsCurrency:
	"""Mixin: a new record's `currency` comes from Inventory Settings unless one was sent.

	Frappe fills any field called "currency" with the site's default currency (ZAR on some sites)
	before validate runs, so this has to happen right after Frappe sets its defaults."""

	def _set_defaults(self):
		sent = self.get("currency")
		super()._set_defaults()
		if self.is_new() and not sent:
			self.currency = default_currency()
