# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""A month's airtime for many lines: one approval for the total, one Airtime expense per row."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate

from vertex_inventory import approval, money
from vertex_inventory.movement_rules import LINE, LINE_DEAD
from vertex_inventory.vertex_inventory.doctype.equipment_expense.equipment_expense import BATCH_CANCEL
from vertex_inventory.vertex_inventory.doctype.inventory_settings.inventory_settings import SettingsCurrency

KEY = ("month", "top_up_date", "currency", "total")


class AirtimeBatch(SettingsCurrency, Document):
	def needs_approval(self) -> bool:
		return flt(self.total_ugx) >= money.threshold("expense_approval_threshold")

	def approval_key(self) -> tuple:
		return (tuple(str(self.get(k) or "") for k in KEY),
			tuple((r.line, flt(r.amount)) for r in self.rows))

	def approval_label(self) -> str:
		return _("Airtime batch {0}").format(self.name)

	def validate(self):
		self.month = money.month_start(self.month)
		if money.month_start(self.top_up_date) != self.month:
			frappe.throw(_("The top-up date must be in the batch's month."))
		seen = set()
		self.total = 0
		for row in self.rows:
			if row.line in seen:
				frappe.throw(_("Row {0}: line {1} is already in this batch.").format(row.idx, row.line))
			seen.add(row.line)
			status = frappe.db.get_value(LINE, row.line, "status")
			if status in LINE_DEAD:
				frappe.throw(_("Row {0}: line {1} is {2}.").format(row.idx, row.line, status))
			if flt(row.amount) <= 0:
				frappe.throw(_("Row {0}: the amount must be more than 0.").format(row.idx))
			if self.docstatus == 0:
				row.expense = None
			self.total = flt(self.total + flt(row.amount), 2)
		money.apply(self, "total", "total_ugx", "top_up_date")
		approval.guard(self)

	def before_submit(self):
		money.check_receipt(self, "total_ugx")
		approval.check(self)

	def on_submit(self):
		for row in self.rows:
			expense = frappe.get_doc({
				"doctype": "Equipment Expense", "expense_type": "Airtime", "line": row.line,
				"expense_date": self.top_up_date, "amount": row.amount, "currency": self.currency,
				"supplier": self.supplier, "receipt": self.receipt, "paid_by": self.paid_by,
				"payment_method": self.payment_method, "note": row.note, "airtime_batch": self.name,
				"approved_by": self.approved_by, "approved_at": self.approved_at,
			})
			# the batch was approved as a whole and carries the receipt
			expense.flags.from_batch = True
			expense.flags.inherit_approval = True
			expense.insert(ignore_permissions=True)
			expense.submit()
			row.db_set("expense", expense.name)

	def on_cancel(self):
		frappe.flags[BATCH_CANCEL] = True
		try:
			for name in frappe.get_all("Equipment Expense", filters={"airtime_batch": self.name, "docstatus": 1},
					pluck="name"):
				expense = frappe.get_doc("Equipment Expense", name)
				expense.flags.ignore_permissions = True
				expense.cancel()
		finally:
			frappe.flags[BATCH_CANCEL] = False
