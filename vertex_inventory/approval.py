# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Approval, shared by every document that needs an approver.

A document that uses it defines needs_approval() (does it need approving now?), approval_key()
(the values an approval covers; changing them clears it) and approval_label() (how to name it).
Its validate() calls guard(), its before_submit/on_submit calls check(). Only approve() sets
approved_by / approved_at: an Inventory Approver or Manager, on a draft that needs approval,
who did not create it (unless they are a Manager)."""

import frappe
from frappe import _
from frappe.utils import now_datetime

from vertex_inventory.permissions import APPROVER, MANAGER

APPROVABLE = ("Inventory Movement", "Equipment Purchase", "Equipment Expense", "Airtime Batch")


def has_any_role(user: str, *roles: str) -> bool:
	return user == "Administrator" or not set(roles).isdisjoint(frappe.get_roles(user))


def can_approve(user: str | None = None) -> bool:
	return has_any_role(user or frappe.session.user, APPROVER, MANAGER)


def guard(doc):
	"""In validate: approval cannot be typed in, and changing what it covers clears it."""
	if doc.flags.get("inherit_approval"):
		return
	if doc.is_new():
		doc.approved_by = doc.approved_at = None
		return
	before = doc.get_doc_before_save()
	if not before:
		return
	if (doc.approved_by, str(doc.approved_at or "")) != (before.approved_by, str(before.approved_at or "")):
		frappe.throw(_("Approval is given only with the Approve action."), frappe.PermissionError)
	if before.approved_by and doc.approval_key() != before.approval_key():
		doc.approved_by = doc.approved_at = None
		frappe.msgprint(_("This changed after it was approved, so the approval was cleared. Ask for approval again."),
			alert=True)


def check(doc):
	"""Before the document takes effect: approved by someone allowed to, if it needs it."""
	if doc.flags.get("inherit_approval") or not doc.needs_approval():
		return
	if not (doc.approved_by and doc.approved_at):
		frappe.throw(_("{0} needs an Inventory Approver to approve it first.").format(doc.approval_label()),
			title=_("Approval needed"))
	if not can_approve(doc.approved_by):
		frappe.throw(_("{0} no longer holds an approver role; ask for approval again.").format(doc.approved_by))
	if doc.approved_by == doc.owner and not has_any_role(doc.approved_by, MANAGER):
		frappe.throw(_("The person who created this cannot approve it."))


def notify(user: str, subject: str, doc):
	frappe.get_doc({
		"doctype": "Notification Log",
		"for_user": user,
		"from_user": frappe.session.user,
		"type": "Alert",
		"subject": subject,
		"document_type": doc.doctype,
		"document_name": doc.name,
	}).insert(ignore_permissions=True)


def _load(doctype: str, name: str):
	if doctype not in APPROVABLE:
		frappe.throw(_("{0} is not approved this way.").format(doctype))
	return frappe.get_doc(doctype, name)


@frappe.whitelist()
def approve(doctype: str, name: str):
	user = frappe.session.user
	if not can_approve(user):
		frappe.throw(_("Only an Inventory Approver or Manager can approve."), frappe.PermissionError)
	doc = _load(doctype, name)
	if doc.docstatus != 0:
		frappe.throw(_("Only a draft can be approved."))
	if not doc.needs_approval():
		frappe.throw(_("{0} does not need approval.").format(doc.approval_label()))
	if user == doc.owner and not has_any_role(user, MANAGER):
		frappe.throw(_("You created this {0}; another approver must approve it.").format(_(doctype).lower()),
			frappe.PermissionError)
	doc.db_set({"approved_by": user, "approved_at": now_datetime()}, notify=True)
	return {"approved_by": doc.approved_by, "approved_at": doc.approved_at}


@frappe.whitelist()
def request_approval(doctype: str, name: str):
	doc = _load(doctype, name)
	doc.check_permission("write")
	if doc.docstatus != 0 or not doc.needs_approval():
		frappe.throw(_("Only a draft that needs approval can be sent for approval."))
	approvers = sorted(set(frappe.get_all("Has Role", filters={"role": APPROVER, "parenttype": "User"}, pluck="parent"))
		& set(frappe.get_all("User", filters={"enabled": 1}, pluck="name")))
	for approver in approvers:
		notify(approver, _("{0} ({1}) is waiting for your approval.").format(doc.name, doc.approval_label()), doc)
	return approvers
