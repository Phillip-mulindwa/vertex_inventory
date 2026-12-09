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



def schedule_note() -> str:
	"""Shown above the schedule times: they are Kampala times, and what that is in the site's time."""
	zone = get_system_timezone()
	if zone == KAMPALA:
		return _("Times below are Kampala time (the site's time zone).")
	from vertex_inventory import weekly

	now_k = weekly.now()
	return _("Times below are Kampala time. This site's time zone is {0}; jobs convert, so they still fire at the "
		"Kampala times (Kampala now: {1}, site time now: {2}). System Settings is left unchanged.").format(
		zone, now_k.strftime("%a %H:%M"), weekly.to_system(now_k).strftime("%a %H:%M"))


@frappe.whitelist()
def schedule_times() -> dict:
	"""The schedule note plus each schedule time in Kampala and in site time, for the Settings form."""
	frappe.only_for(("Inventory Manager", "System Manager"))
	from datetime import datetime

	from vertex_inventory import weekly

	s = frappe.get_single("Inventory Settings")
	today = weekly.now().date()
	out = []
	for field in ("weekly_check_open", "weekly_check_deadline", "weekly_reminder_time", "weekly_escalate_time",
			"take_out_return_by"):
		if value := s.get(field):
			k = datetime.combine(today, get_time(value))
			out.append({"field": field, "label": _(s.meta.get_label(field)), "kampala": k.strftime("%H:%M"),
				"site": weekly.to_system(k).strftime("%H:%M")})
	return {"note": schedule_note(), "zone": get_system_timezone(), "kampala": get_system_timezone() == KAMPALA,
		"times": out}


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
