# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Who sees which assets and lines.

Inventory Manager, Approver and Clerk see every record (their DocType permissions decide the
rest). Everyone else sees only what they hold, and an Inventory Team Lead also sees their team's
records. A user's team is vertex_outreach's team_of_user(), used as-is; no team, no team records."""

import frappe

from vertex_outreach.vertex_outreach.doctype.team.team import team_of_user

MANAGER = "Inventory Manager"
APPROVER = "Inventory Approver"
CLERK = "Inventory Clerk"
TEAM_LEAD = "Inventory Team Lead"
ROLES = (MANAGER, APPROVER, CLERK, TEAM_LEAD)
SEE_ALL = (MANAGER, APPROVER, CLERK)


def sees_all(user: str) -> bool:
	return user == "Administrator" or not set(SEE_ALL).isdisjoint(frappe.get_roles(user))


def lead_team(user: str) -> str | None:
	if TEAM_LEAD not in frappe.get_roles(user):
		return None
	return team_of_user(user)


def _conditions(doctype: str, user: str | None) -> str:
	user = user or frappe.session.user
	if sees_all(user):
		return ""
	table = f"`tab{doctype}`"
	conds = [f"{table}.`holder` = {frappe.db.escape(user)}"]
	if team := lead_team(user):
		conds.append(f"{table}.`team` = {frappe.db.escape(team)}")
	return "(" + " or ".join(conds) + ")"


def _allowed(doc, user: str | None) -> bool:
	user = user or frappe.session.user
	if sees_all(user):
		return True
	if doc.get("holder") and doc.get("holder") == user:
		return True
	team = lead_team(user)
	return bool(team and doc.get("team") == team)


def asset_conditions(user=None, doctype=None):
	return _conditions("Inventory Asset", user)


def line_conditions(user=None, doctype=None):
	return _conditions("Phone Line", user)


def asset_permission(doc, ptype=None, user=None, debug=False):
	return _allowed(doc, user)


def line_permission(doc, ptype=None, user=None, debug=False):
	return _allowed(doc, user)


# movements --------------------------------------------------------------------------------
MOVEMENT_SEE_ALL = (MANAGER, CLERK, APPROVER)
READ_PTYPES = ("read", "select", "print", "email")


def movement_conditions(user=None, doctype=None):
	"""Others see movements they made, that were addressed to them, or that carry an item they
	(or, for a Team Lead, their team) hold now."""
	user = user or frappe.session.user
	if user == "Administrator" or not set(MOVEMENT_SEE_ALL).isdisjoint(frappe.get_roles(user)):
		return ""
	u = frappe.db.escape(user)
	held = f"x.`holder` = {u}"
	if team := lead_team(user):
		held += f" or x.`team` = {frappe.db.escape(team)}"
	return f"""(`tabInventory Movement`.`owner` = {u} or `tabInventory Movement`.`to_user` = {u}
		or exists (select 1 from `tabInventory Movement Item` i
			where i.parent = `tabInventory Movement`.name and i.parenttype = 'Inventory Movement'
			and ((i.item_type = 'Inventory Asset' and i.item in (select x.name from `tabInventory Asset` x where {held}))
				or (i.item_type = 'Phone Line' and i.item in (select x.name from `tabPhone Line` x where {held})))))"""


def _holds_any(doc, user: str) -> bool:
	team = lead_team(user)
	for row in doc.get("items") or []:
		if row.item_type not in ("Inventory Asset", "Phone Line"):
			continue
		holder, item_team = frappe.db.get_value(row.item_type, row.item, ["holder", "team"]) or (None, None)
		if (holder and holder == user) or (team and item_team == team):
			return True
	return False


def movement_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if user == "Administrator" or roles & {MANAGER, CLERK}:
		return True
	ptype = ptype or "read"
	if ptype in READ_PTYPES:
		if APPROVER in roles:
			return True
		return doc.get("owner") == user or doc.get("to_user") == user or _holds_any(doc, user)
	# write / create / submit: only their own movements (validate limits the types and items; the
	# role table gives them no cancel, amend or delete)
	is_new = doc.is_new() if hasattr(doc, "is_new") else not doc.get("name")
	if ptype == "create" or is_new:
		return True
	return doc.get("owner") == user


# weekly checks ----------------------------------------------------------------------------
def weekly_check_conditions(user=None, doctype=None):
	"""Holders see their own checks, team leads their team's; staff see all."""
	user = user or frappe.session.user
	if user == "Administrator" or not set(MOVEMENT_SEE_ALL).isdisjoint(frappe.get_roles(user)):
		return ""
	conds = [f"`tabWeekly Check`.`holder` = {frappe.db.escape(user)}"]
	if team := lead_team(user):
		conds.append(f"`tabWeekly Check`.`team` = {frappe.db.escape(team)}")
	return "(" + " or ".join(conds) + ")"


def weekly_check_permission(doc, ptype=None, user=None, debug=False):
	user = user or frappe.session.user
	roles = set(frappe.get_roles(user))
	if user == "Administrator" or roles & {MANAGER, CLERK}:
		return True
	if (ptype or "read") not in READ_PTYPES:
		return False  # answers go through submit_check / lead_verify, which check the person
	if APPROVER in roles:
		return True
	team = lead_team(user)
	return doc.get("holder") == user or bool(team and doc.get("team") == team)
