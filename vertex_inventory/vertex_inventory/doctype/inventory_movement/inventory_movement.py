# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""A movement of one type carrying one or more items (e.g. a whole kit).

Drafts change nothing. Submitting applies the movement through movement_engine; cancelling undoes
it. Approval, acknowledgement and the kit helper are the whitelisted functions below."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, now_datetime

from vertex_inventory import approval
from vertex_inventory import movement_engine as engine
from vertex_inventory.movement_rules import (
	APPROVAL_TYPES, ASSET, BULK, BYOD, NOTIFY_TYPES, RULES, SELF_SERVICE_TYPES, item_types,
)
from vertex_inventory.permissions import APPROVER, MANAGER
from vertex_inventory.vertex_inventory.doctype.device_agreement.device_agreement import check_handover

ROW_KEY = ("item_type", "item", "qty", "condition", "device", "slot", "from_location", "to_location")


QUIET_FLAG = "inventory_quiet"  # count-day import: one summary per holder instead of one per movement


class InventoryMovement(Document):
	def onload(self):
		user = frappe.session.user
		self.set_onload("needs_approval", self.movement_type in APPROVAL_TYPES)
		self.set_onload("can_approve", engine.has_any_role(user, APPROVER, MANAGER))
		self.set_onload("can_acknowledge", self.docstatus == 1 and self.movement_type in NOTIFY_TYPES
			and self.to_holder_type == "Person" and self.to_user == user and not self.acknowledged_by)

	def validate(self):
		rule = RULES.get(self.movement_type)
		if not rule:
			frappe.throw(_("Unknown movement type {0}.").format(self.movement_type))
		if not self.items:
			frappe.throw(_("Add at least one item."))
		seen = set()
		for row in self.items:
			if self.docstatus == 0:
				row.before_state = row.after_state = None
				row.auto_added = 0
			if row.item_type not in item_types(rule):
				frappe.throw(_("Row {0}: {1} moves {2} items only.").format(
					row.idx, _(self.movement_type), _(" / ").join(_(t) for t in item_types(rule))))
			if row.item_type == BULK:
				if cint(row.qty) <= 0:
					frappe.throw(_("Row {0}: the quantity must be more than 0.").format(row.idx))
			else:
				row.qty = 0
				if row.item in seen:
					frappe.throw(_("Row {0}: {1} is already in this movement.").format(row.idx, row.item))
				seen.add(row.item)
		approval.guard(self)
		if not frappe.flags.get(engine.RECEIVE_FLAG):
			self.purchase = None  # set only by the purchase that receives
		if not frappe.flags.get(engine.SYSTEM_FLAG):
			# set only by the check / count that raises it, and kept from then on
			before = None if self.is_new() else self.get_doc_before_save()
			self.source_doctype = before.source_doctype if before else None
			self.source_name = before.source_name if before else None
		if rule.system_only and not frappe.flags.get(engine.SYSTEM_FLAG):
			frappe.throw(_("{0} is made only by the system.").format(_(self.movement_type)))
		if rule.purchase_only and not frappe.flags.get(engine.RECEIVE_FLAG):
			frappe.throw(_("{0} is made only by an Equipment Purchase.").format(_(self.movement_type)))
		self.guard_acknowledgement()
		check_self_service(self)
		if self.docstatus == 0 and self.movement_type in NOTIFY_TYPES and not frappe.flags.get(QUIET_FLAG):
			check_handover(self, final=False)

	# approval (vertex_inventory.approval)
	def needs_approval(self) -> bool:
		return self.movement_type in APPROVAL_TYPES

	def approval_key(self) -> tuple:
		return (self.movement_type, tuple(tuple(str(r.get(k) or "") for k in ROW_KEY) for r in self.items))

	def approval_label(self) -> str:
		return _(self.movement_type)

	def guard_acknowledgement(self):
		if self.is_new():
			self.acknowledged_by = self.acknowledged_at = None

	def before_update_after_submit(self):
		before = self.get_doc_before_save()
		if before and (self.acknowledged_by, str(self.acknowledged_at or "")) != (
				before.acknowledged_by, str(before.acknowledged_at or "")):
			frappe.throw(_("Only the recipient can acknowledge, with the Acknowledge action."), frappe.PermissionError)

	def before_submit(self):
		if self.movement_type in NOTIFY_TYPES and not frappe.flags.get(QUIET_FLAG):
			check_handover(self, final=True)

	def on_submit(self):
		check_self_service(self)
		engine.submit(self)
		from vertex_inventory import lost

		lost.on_lost(self)
		from vertex_inventory.api import clear_cache

		clear_cache()
		if self.movement_type in NOTIFY_TYPES and self.to_holder_type == "Person" and self.to_user \
				and not frappe.flags.get(QUIET_FLAG):
			from vertex_inventory.validators import items_text

			approval.notify(self.to_user, _("{0} issued to you on {1}. Please acknowledge.").format(
				items_text(len(self.items)), self.name), self)

	def on_cancel(self):
		engine.cancel(self)
		from vertex_inventory.api import clear_cache

		clear_cache()


def check_self_service(doc):
	"""Anyone who is not a Clerk or Manager may only report lost / take out items they hold."""
	user = frappe.session.user
	if engine.is_staff(user):
		return
	if doc.movement_type not in SELF_SERVICE_TYPES:
		frappe.throw(_("You can only record {0} for items you hold.").format(
			_(" or ").join(_(t) for t in SELF_SERVICE_TYPES)), frappe.PermissionError)
	for row in doc.items:
		if row.auto_added:
			continue
		if frappe.db.get_value(row.item_type, row.item, "holder") != user:
			frappe.throw(_("Row {0}: {1} is not held by you.").format(row.idx, row.item), frappe.PermissionError)


@frappe.whitelist()
def approve(movement_name: str):
	return approval.approve("Inventory Movement", movement_name)


@frappe.whitelist()
def request_approval(movement_name: str):
	return approval.request_approval("Inventory Movement", movement_name)


@frappe.whitelist()
def acknowledge(movement_name: str):
	doc = frappe.get_doc("Inventory Movement", movement_name)
	if doc.docstatus != 1 or doc.movement_type not in NOTIFY_TYPES or doc.to_holder_type != "Person":
		frappe.throw(_("Only a submitted issue or transfer to a person can be acknowledged."))
	if frappe.session.user != doc.to_user:
		frappe.throw(_("Only {0} can acknowledge this movement.").format(doc.to_user), frappe.PermissionError)
	if doc.acknowledged_by:
		frappe.throw(_("Already acknowledged on {0}.").format(doc.acknowledged_at))
	doc.db_set({"acknowledged_by": frappe.session.user, "acknowledged_at": now_datetime()}, notify=True)
	return {"acknowledged_by": doc.acknowledged_by, "acknowledged_at": doc.acknowledged_at}


@frappe.whitelist()
def make_kit_issue(user: str, kit_template: str):
	"""A DRAFT Issue of free In store assets for each kit line, and what could not be filled."""
	if not engine.is_staff():
		frappe.throw(_("Only an Inventory Clerk or Manager can issue kits."), frappe.PermissionError)
	kit = frappe.get_doc("Kit Template", kit_template)
	on_drafts = dict(frappe.db.sql("""
		select i.item, i.parent from `tabInventory Movement Item` i
		join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
		where m.docstatus = 0 and i.item_type = %s""", ASSET))
	chosen, shortfalls = [], []
	for line in kit.lines:
		qty = cint(line.qty)
		if frappe.db.get_value("Inventory Category", line.category, "tracking") != "Asset":
			shortfalls.append({"category": line.category, "needed": qty, "found": 0, "on_drafts": [],
				"message": _("{0} × {1}: bulk items are issued separately as stock.").format(line.category, qty)})
			continue
		in_store = frappe.get_all(ASSET, filters={"category": line.category, "status": "In store",
			"ownership": ["!=", BYOD], "name": ["not in", chosen or [""]]}, pluck="name", order_by="name")
		free = [a for a in in_store if a not in on_drafts]
		take = free[:qty]
		chosen += take
		if len(take) < qty:
			held = [{"asset": a, "movement": on_drafts[a]} for a in in_store if a in on_drafts]
			message = _("{0}: needed {1}, found {2} free.").format(line.category, qty, len(take))
			if held:
				message += " " + _("On other drafts: {0}.").format(
					", ".join(f"{h['asset']} ({h['movement']})" for h in held))
			shortfalls.append({"category": line.category, "needed": qty, "found": len(take), "on_drafts": held,
				"message": message})
	movement = None
	if chosen:
		doc = frappe.get_doc({
			"doctype": "Inventory Movement", "movement_type": "Issue", "to_holder_type": "Person",
			"to_user": user, "reason": _("Kit: {0}").format(kit.name),
			"items": [{"item_type": ASSET, "item": name} for name in chosen],
		}).insert()
		movement = doc.name
	return {"movement": movement, "count": len(chosen), "shortfalls": shortfalls}
