# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""A user cannot be disabled while they still hold inventory."""

import frappe
from frappe import _

from vertex_inventory.movement_engine import outstanding
from vertex_inventory.movement_rules import ASSET, LINE, LINE_DEAD


def items_held_by(user: str) -> list[str]:
	"""What `user` still holds: live assets and lines (lost or retired ones are not "held"),
	and bulk quantities issued to them and not returned."""
	assets = frappe.get_all(ASSET, filters={"holder": user, "status": ["not in", ("Lost or stolen", "Retired")]},
		pluck="name", order_by="name")
	lines = frappe.get_all(LINE, filters={"holder": user, "status": ["not in", LINE_DEAD]}, pluck="name",
		order_by="name")
	bulk = [f"{item} × {qty}" for item, qty in sorted(outstanding(user).items())]
	return assets + lines + bulk


def esims_on_own_phones(user: str) -> list[str]:
	"""Company lines installed on personal (BYOD) phones that `user` owns."""
	phones = frappe.get_all(ASSET, filters={"ownership": "Personal (BYOD)", "byod_owner_user": user}, pluck="name")
	return [f"{l.name} ({l.in_device})" for l in frappe.get_all(LINE, filters={"in_device": ["in", phones or [""]],
		"location_kind": "In phone", "status": ["not in", LINE_DEAD]}, fields=["name", "in_device"], order_by="name")]


def block_disable_while_holding(doc, method=None):
	if doc.is_new() or doc.enabled:
		return
	before = doc.get_doc_before_save()
	if not before or not before.enabled:
		return
	if held := items_held_by(doc.name):
		frappe.throw(
			_("{0} still holds: {1}. Return or transfer these before disabling the account.").format(
				doc.name, ", ".join(held)),
			title=_("Still holding inventory"),
		)
	if esims := esims_on_own_phones(doc.name):
		frappe.throw(
			_("Company eSIMs are still installed on {0}'s own phone: {1}. Remove them before disabling the account.")
			.format(doc.full_name or doc.name, ", ".join(esims)),
			title=_("Company eSIMs on a personal phone"),
		)
