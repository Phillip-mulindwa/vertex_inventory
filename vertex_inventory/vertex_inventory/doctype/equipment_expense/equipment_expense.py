# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Money spent on an asset, a line, a person or a team. Airtime keeps the line's last top-up;
every submitted expense counts in the asset's / line's total cost."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from vertex_inventory import approval, costs, money
from vertex_inventory.movement_engine import save_record
from vertex_inventory.movement_rules import ASSET, LINE
from vertex_inventory.vertex_inventory.doctype.inventory_settings.inventory_settings import SettingsCurrency

NEEDS_LINE = ("Airtime", "Data bundle")
NEEDS_ASSET = ("Repair",)
KEY = ("expense_type", "asset", "line", "for_user", "team", "supplier", "amount", "currency", "expense_date")
BATCH_CANCEL = "inventory_airtime_batch_cancel"


class EquipmentExpense(SettingsCurrency, Document):
	# approval
	def needs_approval(self) -> bool:
		return flt(self.amount_ugx) >= money.threshold("expense_approval_threshold")

	def approval_key(self) -> tuple:
		return tuple(str(self.get(k) or "") for k in KEY)

	def approval_label(self) -> str:
		return _("{0} expense {1}").format(_(self.expense_type), self.name)

	def validate(self):
		if flt(self.amount) <= 0:
			frappe.throw(_("The amount must be more than 0."))
		if self.expense_type in NEEDS_LINE and not self.line:
			frappe.throw(_("{0} needs the line it was for.").format(_(self.expense_type)))
		if self.expense_type in NEEDS_ASSET and not self.asset:
			frappe.throw(_("{0} needs the asset it was for.").format(_(self.expense_type)))
		if self.expense_type != "Other":
			for doctype, name in ((ASSET, self.asset), (LINE, self.line)):
				if name and frappe.db.get_value(doctype, name, "status") == "Retired":
					frappe.throw(_("{0} is Retired: only an expense of type Other can be recorded against it.").format(name),
						title=_("Retired"))
		if self.expense_type in NEEDS_LINE and frappe.db.get_value(LINE, self.line, "status") == "Lost":
			frappe.throw(_("Line {0} is Lost: no {1} can be bought for it.").format(self.line, _(self.expense_type)),
				title=_("Lost line"))
		money.apply(self, "amount", "amount_ugx", "expense_date")
		approval.guard(self)
		if not self.flags.get("from_batch") and self.is_new():
			self.airtime_batch = None
		if not self.flags.get("from_repair_job") and self.is_new():
			self.repair_job = None

	def before_submit(self):
		if not self.flags.get("from_batch"):
			money.check_receipt(self, "amount_ugx")
		approval.check(self)

	def on_submit(self):
		if self.expense_type == "Airtime":
			set_last_top_up(self.line)
			if frappe.db.get_value(LINE, self.line, "status") == "At risk":
				from vertex_inventory.weekly import system_movement

				system_movement("Clear at risk", LINE, self.line, _("Topped up by {0}.").format(self.name))
		costs.refresh(asset=self.asset, line=self.line)
		if self.repair_job:
			frappe.db.set_value("Repair Job", self.repair_job, "status", "Closed")

	def before_cancel(self):
		if self.airtime_batch and not frappe.flags.get(BATCH_CANCEL):
			frappe.throw(_("This expense belongs to airtime batch {0}: cancel the batch.").format(self.airtime_batch))

	def on_cancel(self):
		if self.expense_type == "Airtime":
			set_last_top_up(self.line)
		costs.refresh(asset=self.asset, line=self.line)
		if self.repair_job:
			# the missing cost shows up again
			frappe.db.set_value("Repair Job", self.repair_job, "status", "Returned")


def set_last_top_up(line: str):
	"""The line's last top-up = its latest submitted Airtime expense (a protected field)."""
	latest = frappe.db.sql("""select max(expense_date) from `tabEquipment Expense`
		where docstatus = 1 and expense_type = 'Airtime' and line = %s""", line)[0][0]
	current = frappe.db.get_value(LINE, line, "last_top_up")
	if (getdate(latest) if latest else None) != (getdate(current) if current else None):
		save_record(LINE, line, {"last_top_up": latest})
