# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Buying equipment. Submitting creates the assets and phone lines (one per unit row) and receives
everything, bulk included, with one Receive movement. Cancelling undoes that only while every
created item is untouched."""

from contextlib import contextmanager

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt

from vertex_inventory import approval, money
from vertex_inventory.custody import RECEIVE_FLAG
from vertex_inventory.movement_rules import ASSET, BULK, LINE
from vertex_inventory.validators import check_imei, clean, normalise_number
from vertex_inventory.vertex_inventory.doctype.inventory_settings.inventory_settings import SettingsCurrency

KIND_TYPE = {"Asset": ASSET, "Phone Line": LINE, "Bulk Item": BULK}
LINE_KEY = ("item_kind", "category", "bulk_item", "qty", "unit_price")
UNIT_KEY = ("line_no", "serial_no", "imei_1", "imei_2", "number", "network", "iccid")


@contextmanager
def receiving():
	frappe.flags[RECEIVE_FLAG] = True
	try:
		yield
	finally:
		frappe.flags[RECEIVE_FLAG] = False


class EquipmentPurchase(SettingsCurrency, Document):
	# approval
	def needs_approval(self) -> bool:
		return flt(self.total_ugx) >= money.threshold("purchase_approval_threshold")

	def approval_key(self) -> tuple:
		return (self.supplier, self.currency, flt(self.total),
			tuple(tuple(str(r.get(k) or "") for k in LINE_KEY) for r in self.lines),
			tuple(tuple(str(r.get(k) or "") for k in UNIT_KEY) for r in self.units))

	def approval_label(self) -> str:
		return _("Purchase {0}").format(self.name)

	def validate(self):
		if not self.to_location:
			self.to_location = frappe.db.get_single_value("Inventory Settings", "default_office_location")
		self.check_lines()
		self.check_units()
		money.apply(self, "total", "total_ugx", "purchase_date")
		approval.guard(self)
		if self.docstatus == 0:
			self.receive_movement = None

	def check_lines(self):
		self.total = 0
		for row in self.lines:
			if cint(row.qty) < 1:
				frappe.throw(_("Line {0}: the quantity must be at least 1.").format(row.idx))
			if flt(row.unit_price) < 0:
				frappe.throw(_("Line {0}: the unit price cannot be negative.").format(row.idx))
			if row.item_kind == "Asset":
				if frappe.db.get_value("Inventory Category", row.category, "tracking") != "Asset":
					frappe.throw(_("Line {0}: choose an Asset category.").format(row.idx))
				row.bulk_item = None
			elif row.item_kind == "Bulk Item":
				if not row.bulk_item:
					frappe.throw(_("Line {0}: choose the bulk item.").format(row.idx))
				row.category = None
			else:
				row.category = row.bulk_item = None
			row.amount = flt(cint(row.qty) * flt(row.unit_price), 2)
			self.total = flt(self.total + row.amount, 2)

	def check_units(self):
		"""One unit row per phone/laptop/SIM, with the same rules as the records themselves."""
		lines = {row.idx: row for row in self.lines}
		counts = {}
		serials, imeis, numbers, iccids = {}, {}, {}, {}

		def once(seen: dict, value, what: str, unit):
			if value in seen:
				frappe.throw(_("Unit {0}: {1} {2} is also on unit {3}.").format(unit.idx, what, value, seen[value]),
					frappe.UniqueValidationError, title=_("Duplicate in this purchase"))
			seen[value] = unit.idx

		for unit in self.units:
			line = lines.get(cint(unit.line_no))
			if not line or line.item_kind == "Bulk Item":
				frappe.throw(_("Unit {0}: line {1} is not an Asset or Phone Line line.").format(unit.idx, unit.line_no))
			counts[line.idx] = counts.get(line.idx, 0) + 1
			if line.item_kind == "Asset":
				unit.number = unit.network = unit.iccid = None
				for field in ("serial_no", "imei_1", "imei_2"):
					unit.set(field, clean(unit.get(field)))
				check_imei(unit.imei_1, _("Unit {0} IMEI 1").format(unit.idx))
				check_imei(unit.imei_2, _("Unit {0} IMEI 2").format(unit.idx))
				if unit.serial_no:
					once(serials, unit.serial_no, _("serial no"), unit)
					if dup := frappe.db.get_value(ASSET, {"serial_no": unit.serial_no}):
						frappe.throw(_("Unit {0}: serial no {1} is already on {2}.").format(unit.idx, unit.serial_no, dup),
							frappe.UniqueValidationError)
				for imei in filter(None, (unit.imei_1, unit.imei_2)):
					once(imeis, imei, _("IMEI"), unit)
					if dup := frappe.get_all(ASSET, or_filters={"imei_1": imei, "imei_2": imei}, pluck="name", limit=1):
						frappe.throw(_("Unit {0}: IMEI {1} is already on {2}.").format(unit.idx, imei, dup[0]),
							frappe.UniqueValidationError)
			else:
				unit.serial_no = unit.imei_1 = unit.imei_2 = None
				if not unit.network:
					frappe.throw(_("Unit {0}: choose the network.").format(unit.idx))
				unit.number = normalise_number(unit.number, unit.network)
				once(numbers, unit.number, _("number"), unit)
				if frappe.db.exists(LINE, unit.number):
					frappe.throw(_("Unit {0}: line {1} already exists.").format(unit.idx, unit.number),
						frappe.UniqueValidationError)
				unit.iccid = clean(unit.iccid)
				if unit.iccid:
					unit.iccid = unit.iccid.replace(" ", "")
					once(iccids, unit.iccid, _("ICCID"), unit)
					if dup := frappe.db.get_value(LINE, {"iccid": unit.iccid}):
						frappe.throw(_("Unit {0}: ICCID {1} is already on line {2}.").format(unit.idx, unit.iccid, dup),
							frappe.UniqueValidationError)

		for line in self.lines:
			if line.item_kind == "Bulk Item":
				continue
			if counts.get(line.idx, 0) != cint(line.qty):
				frappe.throw(_("Line {0} is for {1} but has {2} unit rows: give one row per unit.").format(
					line.idx, cint(line.qty), counts.get(line.idx, 0)), title=_("Units do not match"))

	def before_submit(self):
		money.check_receipt(self, "total_ugx")
		approval.check(self)

	def on_submit(self):
		lines = {row.idx: row for row in self.lines}
		items = []
		with receiving():
			for unit in self.units:
				line = lines[cint(unit.line_no)]
				price_ugx = flt(flt(line.unit_price) * flt(self.exchange_rate), 2)
				if line.item_kind == "Asset":
					doc = frappe.get_doc({
						"doctype": ASSET, "category": line.category, "make": line.make, "model": line.model,
						"ownership": "Company", "condition": "New", "serial_no": unit.serial_no,
						"imei_1": unit.imei_1, "imei_2": unit.imei_2, "purchase_date": self.purchase_date,
						"purchase_price": price_ugx, "currency": money.UGX, "supplier": self.supplier,
						"invoice": self.receipt, "purchase": self.name,
					}).insert(ignore_permissions=True)
				else:
					doc = frappe.get_doc({
						"doctype": LINE, "number": unit.number, "network": unit.network, "iccid": unit.iccid,
						"purchase": self.name, "purchase_price": price_ugx,
					}).insert(ignore_permissions=True)
				items.append({"item_type": doc.doctype, "item": doc.name, "condition": "New" if doc.doctype == ASSET else None})
			for line in self.lines:
				if line.item_kind == "Bulk Item":
					items.append({"item_type": BULK, "item": line.bulk_item, "qty": line.qty,
						"to_location": self.to_location})
			movement = frappe.get_doc({
				"doctype": "Inventory Movement", "movement_type": "Receive", "purchase": self.name,
				"to_location": self.to_location, "reason": _("Purchase {0}").format(self.name), "items": items,
			})
			movement.insert(ignore_permissions=True)
			movement.submit()
		self.db_set("receive_movement", movement.name)

	def on_cancel(self):
		created = created_items(self.name)
		if blockers := blocking_records(created, self.receive_movement):
			frappe.throw(_("This purchase cannot be cancelled because its items have been used: {0}").format(
				"; ".join(blockers)), title=_("Items already in use"))
		with receiving():
			if self.receive_movement:
				frappe.get_doc("Inventory Movement", self.receive_movement).cancel()
			for doctype, name in created:
				# the tag number is not handed out again (named in the controller)
				frappe.delete_doc(doctype, name, ignore_permissions=True)


def created_items(purchase: str) -> list[tuple[str, str]]:
	return [(ASSET, n) for n in frappe.get_all(ASSET, filters={"purchase": purchase}, pluck="name", order_by="name")] + [
		(LINE, n) for n in frappe.get_all(LINE, filters={"purchase": purchase}, pluck="name", order_by="name")]


def blocking_records(created, receive_movement: str | None) -> list[str]:
	"""Everything that used a created item after it was received."""
	blockers = []
	for doctype, name in created:
		for mov, status in frappe.db.sql("""
				select m.name, m.docstatus from `tabInventory Movement Item` i
				join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
				where i.item_type = %s and i.item = %s and m.docstatus < 2 and m.name != %s
				group by m.name, m.docstatus order by m.name""", (doctype, name, receive_movement or "")):
			blockers.append(_("{0} is on movement {1}{2}").format(name, mov, _(" (draft)") if status == 0 else ""))
		field = "asset" if doctype == ASSET else "line"
		for exp in frappe.get_all("Equipment Expense", filters={field: name, "docstatus": 1}, pluck="name"):
			blockers.append(_("{0} has expense {1}").format(name, exp))
		if doctype == ASSET:
			for job in frappe.get_all("Repair Job", filters={"asset": name}, pluck="name"):
				blockers.append(_("{0} has repair job {1}").format(name, job))
			accounts = frappe.get_all("Line Account", or_filters={"running_on": name, "activated_using_device": name},
				pluck="name")
		else:
			accounts = frappe.get_all("Line Account", filters={"line": name}, pluck="name")
		for account in accounts:
			blockers.append(_("{0} is used by line account {1}").format(name, account))
	return blockers
