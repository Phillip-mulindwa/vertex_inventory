# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Everything that runs on its own. One cron entry (every 15 minutes) calls run(); each job
decides from the Kampala time (System Settings time zone, frappe.utils.now_datetime) whether it is
due, and every notification goes through alerts.once(), so a job may run any number of times."""

from datetime import datetime, timedelta

import frappe
from frappe import _
from frappe.utils import cint, flt, fmt_money, get_datetime, get_time, getdate

from vertex_inventory import alerts, weekly
from vertex_inventory.movement_engine import save_record
from vertex_inventory.movement_rules import ASSET, LINE, LINE_DEAD, NOTIFY_TYPES
from vertex_inventory.validators import items_text


def run():
	for job in (open_weekly_checks, remind_weekly_checks, escalate_weekly_checks, weekly_summary, ack_reminders,
			take_out_overdue, repairs_overdue, lines_at_risk, reorder_alerts):
		try:
			job(weekly.now())
			frappe.db.commit()
		except Exception:
			frappe.db.rollback()
			frappe.log_error(title=f"Inventory scheduler: {job.__name__}")


def managers() -> list[str]:
	return alerts.role_users(weekly.settings().alerts_to_role or "Inventory Manager")


def summary_people() -> list[str]:
	return sorted(set(managers()) | {r.user for r in weekly.settings().weekly_summary_to})


# ------------------------------------------------------------------------------ weekly checks


def open_weekly_checks(now: datetime):
	s = weekly.settings()
	if not weekly.on_day(now, s.weekly_check_day):
		return
	if not get_time(s.weekly_check_open) <= now.time() <= get_time(s.weekly_check_deadline):
		return
	from vertex_inventory.vertex_inventory.doctype.weekly_check.weekly_check import create

	week = weekly.week_start(now.date())
	if s.check_mode != "IT scan":
		for holder in weekly.holders():
			if frappe.db.exists("Weekly Check", {"holder": holder, "week_start": week}):
				continue
			items = weekly.holdings(holder)
			if not items:
				continue
			doc = create(holder, week, items)
			alerts.once(f"weekly-open:{doc.name}", "Weekly check", [holder],
				_("Your weekly device check is open: confirm the {0} you hold by {1}.").format(
					items_text(len(items)), get_time(s.weekly_check_deadline).strftime("%H:%M")), doc.doctype, doc.name)
	if s.check_mode != "Holder self-check":
		from vertex_inventory.vertex_inventory.doctype.stock_count.stock_count import make_count

		teams = sorted(set(frappe.get_all(ASSET, filters={"status": "Issued", "team": ["is", "set"]}, pluck="team")))
		for team in teams:
			if not frappe.db.exists("Stock Count", {"count_type": "Weekly spot", "team": team, "week_start": week,
					"docstatus": ["<", 2]}):
				make_count("Weekly spot", team=team)


def remind_weekly_checks(now: datetime):
	s = weekly.settings()
	if not (weekly.on_day(now, s.weekly_reminder_day) and now.time() >= get_time(s.weekly_reminder_time)):
		return
	for check in frappe.get_all("Weekly Check", filters={"week_start": weekly.check_week(now), "docstatus": 0,
			"status": "Pending"}, fields=["name", "holder"]):
		alerts.once(f"weekly-remind:{check.name}", "Weekly check reminder", [check.holder],
			_("Reminder: your weekly device check is still waiting for you."), "Weekly Check", check.name)


def escalate_weekly_checks(now: datetime):
	s = weekly.settings()
	if not (weekly.on_day(now, s.weekly_escalate_day) and now.time() >= get_time(s.weekly_escalate_time)):
		return
	from vertex_inventory.vertex_inventory.doctype.weekly_check.weekly_check import WeeklyCheck  # noqa: F401

	week = weekly.check_week(now)
	missed = []
	for name in frappe.get_all("Weekly Check", filters={"week_start": week, "docstatus": 0, "status": "Pending"},
			pluck="name", order_by="holder"):
		doc = frappe.get_doc("Weekly Check", name)
		doc.status = "Missed"
		doc.system_save("save")
		missed.append(doc)
	if missed:
		alerts.once(f"weekly-escalate:{week}", "Weekly checks missed", summary_people(),
			_("{0} weekly checks were missed for the week of {1}: {2}").format(
				len(missed), week, ", ".join(d.holder for d in missed)), "Weekly Check", missed[0].name)
	# did the check run at all?
	ran = frappe.db.exists("Stock Count", {"count_type": "Weekly spot", "week_start": week}) if s.check_mode == "IT scan" \
		else frappe.db.exists("Weekly Check", {"week_start": week})
	expected = bool(frappe.db.exists(ASSET, {"status": "Issued"})) if s.check_mode == "IT scan" else bool(weekly.holders())
	if not ran and expected:
		alerts.once(f"weekly-norun:{week}", "Weekly check did not run", managers(),
			_("This week's device check did not run (week of {0}).").format(week))


# --------------------------------------------------------------------------- other alerts


def ack_reminders(now: datetime):
	hours = cint(weekly.settings().ack_reminder_hours) or 24
	for mov in frappe.get_all("Inventory Movement", filters={"docstatus": 1, "movement_type": ["in", NOTIFY_TYPES],
			"to_holder_type": "Person", "acknowledged_by": ["is", "not set"],
			"posting_datetime": ["<=", weekly.to_system(now) - timedelta(hours=hours)]}, fields=["name", "owner", "to_user"]):
		alerts.once(f"ack:{mov.name}", "Handover not acknowledged", [mov.owner],
			_("{0} has not acknowledged {1} after {2} hours.").format(mov.to_user, mov.name, hours),
			"Inventory Movement", mov.name)


def take_out_overdue(now: datetime):
	back_by = get_time(weekly.settings().take_out_return_by or "10:00:00")
	people = sorted(set(managers()) | set(alerts.role_users(weekly.CLERK_ROLE)))
	for asset in frappe.get_all(ASSET, filters={"out_overnight": 1, "out_since": ["is", "set"]},
			fields=["name", "holder", "out_since", "out_overdue"]):
		# back by the next morning, Kampala time
		due = datetime.combine(weekly.to_schedule(get_datetime(asset.out_since)).date() + timedelta(days=1), back_by)
		if now < due:
			continue
		if not asset.out_overdue:
			save_record(ASSET, asset.name, {"out_overdue": 1})
		alerts.once(f"takeout:{asset.name}:{get_datetime(asset.out_since).date()}", "Take-out overdue", people,
			_("{0} was taken out by {1} and not checked in by {2}.").format(asset.name, asset.holder,
				due.strftime("%a %H:%M")), ASSET, asset.name)


def repairs_overdue(now: datetime):
	for job in frappe.get_all("Repair Job", filters={"status": "Open", "send_movement": ["is", "set"],
			"expected_return": ["<", now.date()]}, fields=["name", "asset", "repairer", "expected_return"]):
		alerts.once(f"repair:{job.name}:{job.expected_return}", "Repair overdue", managers(),
			_("{0} at {1} was due back on {2} ({3}).").format(job.asset, job.repairer, job.expected_return, job.name),
			"Repair Job", job.name)


def lines_at_risk(now: datetime):
	default_days = cint(weekly.settings().inactive_line_warning_days)
	network_days = {n.name: cint(n.inactivity_warning_days) for n in frappe.get_all("Mobile Network",
		fields=["name", "inactivity_warning_days"]) if cint(n.inactivity_warning_days) > 0}
	for line in frappe.get_all(LINE, filters={"status": ["in", ("Active", "Off")]},
			fields=["name", "network", "last_top_up", "last_checked_working", "creation"]):
		# the network's own window (e.g. giffgaff), else Inventory Settings' inactive_line_warning_days
		days = network_days.get(line.network) or default_days
		if days <= 0:
			continue
		cutoff = now.date() - timedelta(days=days)
		seen = [getdate(d) for d in (line.last_top_up, line.last_checked_working) if d]
		activity = max(seen) if seen else None
		if (activity and activity >= cutoff) or (not activity and getdate(line.creation) >= cutoff):
			continue
		if not alerts.claim(f"atrisk:{line.name}:{activity or 'never'}", "Line at risk", LINE, line.name):
			continue
		weekly.system_movement("Mark at risk", LINE, line.name,
			_("No top-up or working check for {0} days.").format(days))
		alerts.notify(managers(), _("Line {0} is at risk: no top-up or working check since {1}.").format(
			line.name, activity or _("it was added")), LINE, line.name)


def reorder_alerts(now: datetime):
	year, week, _day = now.date().isocalendar()
	people = sorted(set(managers()) | set(alerts.role_users(weekly.CLERK_ROLE)))
	for item in frappe.get_all("Bulk Item", filters={"reorder_level": [">", 0]}, fields=["name", "reorder_level", "unit"]):
		have = cint(frappe.db.sql("select sum(qty) from `tabBulk Item Stock` where parent = %s", item.name)[0][0])
		if have < item.reorder_level:
			alerts.once(f"reorder:{item.name}:{year}-W{week:02d}", "Reorder", people,
				_("{0} is low: {1} {2} left (reorder level {3}).").format(item.name, have, item.unit or "", item.reorder_level),
				"Bulk Item", item.name)


# --------------------------------------------------------------------------- weekly summary


def weekly_summary(now: datetime):
	s = weekly.settings()
	if not (weekly.on_day(now, s.weekly_escalate_day) and now.time() >= get_time(s.weekly_escalate_time)):
		return
	start = weekly.week_start(now.date()) - timedelta(days=7)
	people = summary_people()
	if not people or frappe.db.exists("Inventory Alert Log", {"key": f"summary:{start}"}):
		return
	data = summary_data(start)
	alerts.once(f"summary:{start}", "Weekly summary", people,
		_("Inventory summary for the week of {0}").format(start), message=summary_html(start, data))


def summary_data(start) -> dict:
	"""Per team, for the week starting `start` (Monday) through Sunday."""
	end = start + timedelta(days=7)
	week = weekly.check_week(datetime.combine(end - timedelta(days=1), datetime.min.time()))
	teams = sorted(set(frappe.get_all("Team", filters={"active": 1}, pluck="name")))
	rows = {}
	for team in teams + [None]:
		t = {"team": team}
		team_filter = team if team else ["is", "not set"]
		t["held"] = sum(frappe.db.count(dt, {"team": team_filter, "holder_type": ["!=", "Store"],
			"status": ["not in", dead]}) for dt, dead in ((ASSET, weekly.ASSET_DEAD), (LINE, LINE_DEAD)))
		checks = frappe.get_all("Weekly Check", filters={"week_start": week, "team": team_filter},
			fields=["status", "lead_verified_by"])
		t["confirmed"] = sum(c.status in ("Confirmed", "Has issues", "Submitted late") for c in checks)
		t["verified"] = sum(bool(c.lead_verified_by) for c in checks)
		t["missed"] = sum(c.status == "Missed" for c in checks)
		counts = frappe.get_all("Stock Count", filters={"count_type": "Weekly spot", "week_start": week,
			"team": team_filter, "docstatus": 1}, pluck="name")
		results = frappe.get_all("Stock Count Row", filters={"parent": ["in", counts or [""]]}, pluck="result")
		t["spot_found"], t["spot_missing"] = results.count("Found"), results.count("Missing")
		t["losses"] = cint(frappe.db.sql("""
			select count(*) from `tabInventory Movement Item` i
			join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
			left join `tabInventory Asset` a on i.item_type = 'Inventory Asset' and a.name = i.item
			left join `tabPhone Line` l on i.item_type = 'Phone Line' and l.name = i.item
			where m.docstatus = 1 and m.movement_type in ('Report lost', 'Report line lost')
				and m.posting_datetime >= %s and m.posting_datetime < %s
				and coalesce(a.team, l.team, '') = %s""", (start, end, team or ""))[0][0])
		t["lines_blocked"] = frappe.db.count(LINE, {"team": team_filter, "status": "Blocked"})
		t["lines_at_risk"] = frappe.db.count(LINE, {"team": team_filter, "status": "At risk"})
		t["open_repairs"] = cint(frappe.db.sql("""select count(*) from `tabRepair Job` r
			join `tabInventory Asset` a on a.name = r.asset where r.status = 'Open' and coalesce(a.team, '') = %s""",
			team or "")[0][0])
		if team or any(v for k, v in t.items() if k != "team"):
			rows[team or _("No team")] = t
	spend = flt(frappe.db.sql("""select sum(amount_ugx) from `tabEquipment Expense`
		where docstatus = 1 and expense_date >= %s and expense_date < %s""", (start, end))[0][0]) + flt(frappe.db.sql(
		"""select sum(total_ugx) from `tabEquipment Purchase`
		where docstatus = 1 and purchase_date >= %s and purchase_date < %s""", (start, end))[0][0])
	return {"teams": rows, "spend_ugx": spend}


COLUMNS = (("held", "Items held"), ("confirmed", "Checks done"), ("verified", "Lead-verified"), ("missed", "Missed"),
	("spot_found", "Spot found"), ("spot_missing", "Spot missing"), ("losses", "New losses"),
	("lines_blocked", "Lines blocked"), ("lines_at_risk", "Lines at risk"), ("open_repairs", "Open repairs"))


def summary_html(start, data: dict) -> str:
	from frappe.utils import escape_html

	head = "".join(f"<th>{escape_html(_(label))}</th>" for _key, label in COLUMNS)
	body = "".join(
		f"<tr><td>{escape_html(team)}</td>" + "".join(f"<td>{row[key]}</td>" for key, _label in COLUMNS) + "</tr>"
		for team, row in data["teams"].items())
	return (f"<p>{escape_html(_('Week of {0}').format(start))}</p>"
		f"<table border='1' cellpadding='4' style='border-collapse:collapse'><tr><th>{_('Team')}</th>{head}</tr>{body}</table>"
		f"<p>{escape_html(_('Spend this week: {0} UGX').format(fmt_money(data['spend_ugx'], precision=0)))}</p>")
