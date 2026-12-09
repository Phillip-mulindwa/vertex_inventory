# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""A repair: send() moves the asset to the repairer; mark_returned() brings it back (Fixed) or
leaves it In repair for a Retire (Not fixable), and drafts the expense when there is a cost.

Status: Open → Returned → Closed when its expense is submitted (straight away when free); back to
Returned if that expense is cancelled."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate, today

from vertex_inventory.vertex_inventory.doctype.inventory_settings.inventory_settings import SettingsCurrency

SYSTEM_FIELDS = ("status", "sent_on", "returned_on", "outcome", "cost", "send_movement", "return_movement", "expense")
FLAG = "inventory_repair_job_update"


class RepairJob(SettingsCurrency, Document):
	def validate(self):
		if frappe.flags.get(FLAG):
			return
		if self.is_new():
			for field in SYSTEM_FIELDS:
				self.set(field, None)
			self.status = "Open"
			return
		before = self.get_doc_before_save()
		for field in SYSTEM_FIELDS:
			if before and str(self.get(field) or "") != str(before.get(field) or ""):
				frappe.throw(_("{0} is set by Send and Mark returned.").format(_(self.meta.get_label(field))))

	@property
	def is_overdue(self) -> bool:
		return self.status == "Open" and bool(self.expected_return) and getdate(self.expected_return) < getdate(today())

	def system_set(self, **values):
		frappe.flags[FLAG] = True
		try:
			self.update(values)
			self.save(ignore_permissions=True)
		finally:
			frappe.flags[FLAG] = False


def overdue_jobs() -> list[str]:
	"""Open jobs past their expected return (for alerts later)."""
	return frappe.get_all("Repair Job", filters={"status": "Open", "expected_return": ["<", today()],
		"send_movement": ["is", "set"]}, pluck="name", order_by="expected_return")


def _load(job_name: str) -> RepairJob:
	job = frappe.get_doc("Repair Job", job_name)
	job.check_permission("write")
	return job


@frappe.whitelist()
def send(job_name: str):
	job = _load(job_name)
	if job.send_movement:
		frappe.throw(_("This job was already sent ({0}).").format(job.send_movement))
	movement = frappe.get_doc({
		"doctype": "Inventory Movement", "movement_type": "Send to repair", "repairer": job.repairer,
		"fault": job.fault, "expected_return_date": job.expected_return,
		"reason": _("Repair job {0}").format(job.name),
		"items": [{"item_type": "Inventory Asset", "item": job.asset}],
	})
	movement.insert(ignore_permissions=True)
	movement.submit()
	job.system_set(send_movement=movement.name, sent_on=today())
	return movement.name


@frappe.whitelist()
def mark_returned(job_name: str, outcome: str, cost=0, to_location: str | None = None):
	job = _load(job_name)
	if not job.send_movement:
		frappe.throw(_("Send the job first."))
	if job.returned_on:
		frappe.throw(_("This job was already marked returned."))
	if outcome not in ("Fixed", "Not fixable"):
		frappe.throw(_("The outcome is Fixed or Not fixable."))
	cost = flt(cost)
	if cost < 0:
		frappe.throw(_("The cost cannot be negative."))
	values = {"outcome": outcome, "cost": cost, "returned_on": today(), "status": "Returned" if cost else "Closed"}
	if outcome == "Fixed":
		movement = frappe.get_doc({
			"doctype": "Inventory Movement", "movement_type": "Back from repair",
			"to_location": to_location or frappe.db.get_single_value("Inventory Settings", "default_office_location"),
			"reason": _("Repair job {0}").format(job.name),
			"items": [{"item_type": "Inventory Asset", "item": job.asset, "condition": "Good"}],
		})
		movement.insert(ignore_permissions=True)
		movement.submit()
		values["return_movement"] = movement.name
	# Not fixable: the asset stays In repair until it is retired
	if cost:
		expense = frappe.get_doc({
			"doctype": "Equipment Expense", "expense_type": "Repair", "asset": job.asset, "supplier": job.repairer,
			"amount": cost, "currency": job.currency, "repair_job": job.name,
			"note": _("Repair job {0}: {1}").format(job.name, outcome),
		})
		expense.flags.from_repair_job = True
		expense.insert(ignore_permissions=True)
		values["expense"] = expense.name
	job.system_set(**values)
	return values
