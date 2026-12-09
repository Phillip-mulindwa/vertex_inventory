# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Status and custody are system-managed.

Who holds an asset or a line, where it is and what state it is in change only through an
inventory movement, which sets frappe.flags.inventory_movement before saving. Any other save
(the form, the REST API, frappe.client.set_value, list bulk edit, data import) that changes one
of these fields is refused in validate(). A new record always starts in the store."""

import frappe
from frappe import _
from frappe.utils import cint, cstr, flt, get_datetime, getdate

FLAG = "inventory_movement"
RECEIVE_FLAG = "inventory_purchase_receive"  # an Equipment Purchase is creating, receiving or undoing items
SYSTEM_FLAG = "inventory_system_movement"  # the system (scheduler, airtime, count day) makes a system-only movement
MESSAGE = "This can only be changed through an inventory movement."


class MovementOnlyError(frappe.ValidationError):
	pass


def in_movement() -> bool:
	return bool(frappe.flags.get(FLAG))


def _norm(value, fieldtype: str):
	if fieldtype == "Check":
		return cint(value)
	if value in (None, ""):
		return None
	if fieldtype == "Date":
		return getdate(value)
	if fieldtype == "Datetime":
		return get_datetime(value)
	if fieldtype == "Int":
		return cint(value)
	if fieldtype in ("Currency", "Float"):
		return flt(value)
	return cstr(value)


def guard(doc, fields: tuple[str, ...], start: dict):
	"""Enforce the protection on `doc` (call from validate).

	New record: `start` always applies, whatever was sent; the other protected fields are cleared
	unless a movement is creating it. Existing record: none of `fields` may change outside a movement."""
	if doc.is_new():
		if not in_movement():
			for field in fields:
				doc.set(field, 0 if doc.meta.get_field(field).fieldtype == "Check" else None)
		doc.update(start)
		return

	if in_movement():
		return

	before = doc.get_doc_before_save() or frappe.get_doc(doc.doctype, doc.name)
	changed = []
	for field in fields:
		df = doc.meta.get_field(field)
		if _norm(doc.get(field), df.fieldtype) != _norm(before.get(field), df.fieldtype):
			changed.append(_(df.label))
	if changed:
		frappe.throw(_(MESSAGE), MovementOnlyError, title=_("Read only: {0}").format(", ".join(changed)))


def guard_rows(doc, table: str, keys: tuple[str, ...]):
	"""Child rows of `table` may change only in a movement (new records start with none)."""
	if in_movement():
		return
	if doc.is_new():
		doc.set(table, [])
		return

	def rows(d):
		return sorted(tuple(cstr(r.get(k)) for k in keys) for r in d.get(table) or [])

	before = doc.get_doc_before_save() or frappe.get_doc(doc.doctype, doc.name)
	if rows(doc) != rows(before):
		frappe.throw(_(MESSAGE), MovementOnlyError, title=_("Read only: {0}").format(_(doc.meta.get_label(table))))


def guard_purchase_fields(doc, fields: tuple[str, ...]):
	"""Fields only an Equipment Purchase sets (its link, a line's price): cleared on hand entry,
	never changed afterwards."""
	if frappe.flags.get(RECEIVE_FLAG):
		return
	if doc.is_new():
		for field in fields:
			doc.set(field, None)
		return
	before = doc.get_doc_before_save() or frappe.get_doc(doc.doctype, doc.name)
	for field in fields:
		fieldtype = doc.meta.get_field(field).fieldtype
		if _norm(doc.get(field), fieldtype) != _norm(before.get(field), fieldtype):
			frappe.throw(_("{0} is set only by its purchase.").format(_(doc.meta.get_label(field))),
				MovementOnlyError)
