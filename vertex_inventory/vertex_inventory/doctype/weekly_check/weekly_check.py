# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Each holder's weekly "I still have these" check. Created by the scheduler, answered by the
holder through submit_check(), verified by their team lead through lead_verify().

A check never changes records: what is not with the holder becomes a DRAFT Report lost for IT,
problems become IT to-dos."""

from datetime import timedelta

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from vertex_inventory import weekly
from vertex_inventory.movement_rules import LINE

FLAG = "inventory_weekly_check_update"
SYSTEM_FIELDS = ("week_start", "holder", "team", "status", "submitted_at")
LEAD_FIELDS = ("lead_verified_by", "lead_verified_at")
ANSWERS = ("With me, working", "With me, problem", "Not with me")


class WeeklyCheck(Document):
	def validate(self):
		if frappe.flags.get(FLAG):
			return
		if self.is_new():
			frappe.throw(_("Weekly Checks are created by the system."), frappe.PermissionError)
		before = self.get_doc_before_save()
		for field in SYSTEM_FIELDS + LEAD_FIELDS:
			if before and str(self.get(field) or "") != str(before.get(field) or ""):
				frappe.throw(_("{0} is set by the system.").format(_(self.meta.get_label(field))), frappe.PermissionError)

	def before_submit(self):
		if not frappe.flags.get(FLAG):
			frappe.throw(_("Answer your weekly check from My Items."), frappe.PermissionError)

	def before_update_after_submit(self):
		before = self.get_doc_before_save()
		if not frappe.flags.get(FLAG) and before and any(
				str(self.get(f) or "") != str(before.get(f) or "") for f in LEAD_FIELDS):
			frappe.throw(_("Only the team lead verifies, with the Verify action."), frappe.PermissionError)

	def system_save(self, method: str = "save"):
		frappe.flags[FLAG] = True
		try:
			self.flags.ignore_permissions = True
			getattr(self, method)()
		finally:
			frappe.flags[FLAG] = False


def create(holder: str, week, items) -> "WeeklyCheck":
	from vertex_outreach.vertex_outreach.doctype.team.team import team_of_user

	doc = frappe.get_doc({
		"doctype": "Weekly Check", "week_start": week, "holder": holder, "team": team_of_user(holder),
		"status": "Pending", "rows": [{"item_type": t, "item": n} for t, n in items],
	})
	doc.system_save("insert")
	return doc


def _rows_from(answers) -> dict:
	answers = frappe.parse_json(answers) if isinstance(answers, str) else (answers or [])
	if isinstance(answers, dict):
		answers = [dict(v, item=k) for k, v in answers.items()]
	return {a.get("item"): a for a in answers}


@frappe.whitelist()
def submit_check(name: str, answers, photo: str | None = None):
	doc = frappe.get_doc("Weekly Check", name)
	if frappe.session.user != doc.holder:
		frappe.throw(_("Only {0} can answer this check.").format(doc.holder), frappe.PermissionError)
	if doc.docstatus != 0:
		frappe.throw(_("This check was already submitted."))
	late = doc.status == "Missed"
	if late and now_datetime() >= weekly.opens_at(weekly.week_start(doc.week_start) + timedelta(days=7)):
		frappe.throw(_("This check closed when the next week's check opened."))
	settings = weekly.settings()
	photo = photo or doc.photo
	if settings.check_mode in ("Holder self-check", "Both") and not photo:
		frappe.throw(_("Add a photo of everything you hold."), title=_("Photo needed"))
	given = _rows_from(answers)
	issues = []
	for row in doc.rows:
		answer = given.get(row.item) or {}
		row.answer = answer.get("answer")
		if row.answer not in ANSWERS:
			frappe.throw(_("Answer for {0}: With me, working / With me, problem / Not with me.").format(row.item))
		row.note = answer.get("note")
		row.sim_where_recorded = int(bool(answer.get("sim_where_recorded"))) if row.item_type == LINE else 0
		row.whatsapp_running = int(bool(answer.get("whatsapp_running"))) if row.item_type == LINE else 0
		if row.answer != "With me, working" or (row.item_type == LINE and not (
				row.sim_where_recorded and row.whatsapp_running)):
			issues.append(row)
	doc.photo = photo
	doc.submitted_at = now_datetime()
	doc.status = "Submitted late" if late else ("Has issues" if issues else "Confirmed")
	doc.system_save("submit")
	for row in issues:
		why = _("Weekly check {0} by {1}").format(doc.name, doc.holder)
		if row.answer == "Not with me":
			weekly.raise_lost(row.item_type, row.item, doc, _("{0}: not with the holder").format(why))
		elif row.answer == "With me, problem":
			weekly.it_todo(_("{0}: problem with {1}. {2}").format(why, row.item, row.note or ""), row.item_type, row.item)
		else:
			missing = [label for label, ok in ((_("SIM not where recorded"), row.sim_where_recorded),
				(_("WhatsApp not running"), row.whatsapp_running)) if not ok]
			weekly.it_todo(_("{0}: line {1}: {2}. {3}").format(why, row.item, ", ".join(missing), row.note or ""),
				row.item_type, row.item)
	return {"status": doc.status}


@frappe.whitelist()
def lead_verify(name: str):
	doc = frappe.get_doc("Weekly Check", name)
	lead = frappe.db.get_value("Team", doc.team, "team_lead") if doc.team else None
	user = frappe.session.user
	if not lead or user != lead:
		frappe.throw(_("Only the team lead of {0} can verify this check.").format(doc.team or _("the holder's team")),
			frappe.PermissionError)
	if user == doc.holder:
		frappe.throw(_("A lead cannot verify their own check."), frappe.PermissionError)
	if doc.docstatus != 1:
		frappe.throw(_("The holder has not submitted this check yet."))
	if doc.lead_verified_by:
		frappe.throw(_("Already verified by {0}.").format(doc.lead_verified_by))
	doc.lead_verified_by, doc.lead_verified_at = user, now_datetime()
	doc.system_save("save")
	return {"lead_verified_by": doc.lead_verified_by}


def on_doctype_update():
	frappe.db.add_unique("Weekly Check", ["holder", "week_start"], constraint_name="unique_holder_week")
