# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Scheduled alerts that never double-notify.

claim(key) writes the Inventory Alert Log row first; its key is unique, so a second run (or two
runs at once) cannot claim the same alert. Notifications are Notification Logs, plus an email
when an outgoing Email Account exists (never failing when there is none)."""

import frappe
from frappe.utils import now_datetime


def claim(key: str, alert_type: str, reference_doctype: str | None = None, reference_name: str | None = None,
		sent_to=()) -> bool:
	"""True the first time `key` is seen; False ever after."""
	if frappe.db.exists("Inventory Alert Log", {"key": key}):
		return False
	try:
		frappe.db.savepoint("alert_claim")
		frappe.get_doc({
			"doctype": "Inventory Alert Log", "key": key, "alert_type": alert_type,
			"reference_doctype": reference_doctype, "reference_name": reference_name,
			"sent_to": ", ".join(sorted(set(sent_to))), "sent_at": now_datetime(),
		}).insert(ignore_permissions=True)
	except (frappe.DuplicateEntryError, frappe.UniqueValidationError):
		frappe.db.rollback(save_point="alert_claim")
		return False
	return True


def once(key: str, alert_type: str, users, subject: str, reference_doctype: str | None = None,
		reference_name: str | None = None, message: str | None = None) -> bool:
	users = sorted({u for u in users if u})
	if not claim(key, alert_type, reference_doctype, reference_name, users):
		return False
	notify(users, subject, reference_doctype, reference_name, message)
	return True


def notify(users, subject: str, reference_doctype: str | None = None, reference_name: str | None = None,
		message: str | None = None):
	users = sorted({u for u in users if u and u != "Guest"})
	for user in users:
		frappe.get_doc({
			"doctype": "Notification Log", "for_user": user, "type": "Alert", "subject": subject,
			"email_content": message, "document_type": reference_doctype, "document_name": reference_name,
		}).insert(ignore_permissions=True)
	email(users, subject, message or subject)


def email_enabled() -> bool:
	return bool(frappe.db.exists("Email Account", {"enable_outgoing": 1}))


def email(users, subject: str, message: str):
	if not users or not email_enabled():
		return
	try:
		frappe.sendmail(recipients=list(users), subject=subject, message=message)
	except Exception:
		frappe.log_error(title="Inventory alert email failed")


def role_users(role: str | None) -> list[str]:
	if not role:
		return []
	users = frappe.get_all("Has Role", filters={"role": role, "parenttype": "User"}, pluck="parent")
	return [u for u in frappe.get_all("User", filters={"name": ["in", users or [""]], "enabled": 1},
		pluck="name", order_by="name") if u not in ("Administrator", "Guest")]
