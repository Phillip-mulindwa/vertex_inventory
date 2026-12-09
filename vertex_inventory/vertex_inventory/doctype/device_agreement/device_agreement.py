# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""A signed device agreement on file for a person. Handing devices to someone without one warns
(or, with Inventory Settings → Require device agreement, refuses)."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, today


class DeviceAgreement(Document):
	def validate(self):
		if self.signed_on and getdate(self.signed_on) > getdate(today()):
			frappe.throw(_("The signing date cannot be in the future."))
		self.version = (self.version or "").strip() or None


def has_agreement(user: str) -> bool:
	"""On file for `user` (of the current version, when Inventory Settings names one)."""
	filters = {"user": user}
	if version := frappe.db.get_single_value("Inventory Settings", "current_agreement_version"):
		filters["version"] = version
	return bool(frappe.db.exists("Device Agreement", filters))


def check_handover(movement, final: bool):
	"""Warn on save, and refuse on submit if the settings require an agreement."""
	if not (movement.to_holder_type == "Person" and movement.to_user) or has_agreement(movement.to_user):
		return
	message = _("{0} has no signed device agreement on file.").format(frappe.utils.get_fullname(movement.to_user))
	if final and frappe.db.get_single_value("Inventory Settings", "require_device_agreement"):
		frappe.throw(message + " " + _("Add their Device Agreement first."), title=_("Device agreement needed"))
	if final:
		return  # the warning was shown when the draft was saved: once, not again on submit
	frappe.msgprint(message + " " + _("Please get one signed."), title=_("Device agreement"), indicator="orange")
