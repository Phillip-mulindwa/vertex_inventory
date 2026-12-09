# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_system_timezone, get_time

KAMPALA = "Africa/Kampala"


class InventorySettings(Document):
	def validate(self):
		if (self.purchase_approval_threshold or 0) < 0:
			frappe.throw(_("The purchase approval threshold cannot be negative."))
		if (self.inactive_line_warning_days or 0) < 0:
			frappe.throw(_("Inactive line warning days cannot be negative."))
		for field in ("spot_checks_per_team", "ack_reminder_hours"):
			if (self.get(field) or 0) < 0:
				frappe.throw(_("{0} cannot be negative.").format(_(self.meta.get_label(field))))
		if self.weekly_check_open and self.weekly_check_deadline and get_time(self.weekly_check_deadline) <= get_time(
				self.weekly_check_open):
			frappe.throw(_("The weekly check must be due after it opens."))
		zone = get_system_timezone()
		if zone != KAMPALA:
			frappe.msgprint(_("All inventory schedules run in the System Settings time zone, which is {0}, not {1}. "
				"Set it to {1} in System Settings so checks and alerts happen at Kampala times.").format(zone, KAMPALA),
				title=_("Time zone"), indicator="orange")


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
