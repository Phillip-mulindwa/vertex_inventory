# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Shared bits for the inventory script reports."""

import frappe
from frappe import _

from vertex_inventory.permissions import APPROVER, MANAGER

MONEY_ROLES = (MANAGER, APPROVER)


def money_only():
	"""Money reports: Inventory Manager / Approver only (the Report's roles say the same)."""
	if frappe.session.user != "Administrator" and not set(MONEY_ROLES) & set(frappe.get_roles()):
		frappe.throw(_("Only an Inventory Manager or Approver can see money reports."), frappe.PermissionError)


def col(fieldname, label, fieldtype="Data", width=120, options=None):
	c = {"fieldname": fieldname, "label": _(label), "fieldtype": fieldtype, "width": width}
	if options:
		c["options"] = options
	return c


def ugx(fieldname, label, width=130):
	return col(fieldname, label, "Currency", width, options="ugx_currency")


def team_labels() -> dict:
	from vertex_inventory.screens import team_label

	return {t: team_label(t) for t in frappe.get_all("Team", pluck="name")}


def names(users) -> dict:
	users = [u for u in set(users) if u]
	return dict(frappe.get_all("User", filters={"name": ["in", users or [""]]}, fields=["name", "full_name"],
		as_list=True))
