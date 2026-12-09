# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Weekly checks, stock counts and every scheduled alert. Time is always frozen: nothing here
depends on the real clock (the test site's time zone is not Kampala's)."""

import random
from contextlib import contextmanager
from datetime import datetime
from unittest.mock import patch

import frappe
from frappe.utils import add_days

from vertex_inventory import alerts, schedulers, weekly
from vertex_inventory.movement_rules import ASSET, LINE
from vertex_inventory.tests.test_finance import as_user, expense
from vertex_inventory.tests.test_movements import MovementCase
from vertex_inventory.tests.utils import CLERK_USER, force, frozen, make_asset, make_line, make_user, move, state
from vertex_inventory.vertex_inventory.doctype.stock_count import stock_count as counts
from vertex_inventory.vertex_inventory.doctype.weekly_check import weekly_check as checks

H1, H2, LEAD, OUTSIDER = ("inv.wk.h1@example.com", "inv.wk.h2@example.com", "inv.wk.lead@example.com",
	"inv.wk.out@example.com")
TEAM_A, TEAM_B = "_Test Inv Wk Team A", "_Test Inv Wk Team B"
MANAGER = "inv.wk.manager@example.com"
SUMMARY = "inv.wk.summary@example.com"

# the week of Monday 2026-12-07; check day Friday 15:00, reminder Saturday 09:00, escalation Monday 10:00
WEEK = datetime(2026, 12, 7).date()
FRI_OPEN = "2026-12-11 15:00:00"
SAT_REMIND = "2026-12-12 09:00:00"
MON_ESCALATE = "2026-12-14 10:00:00"
NEXT_FRI_OPEN = "2026-12-18 15:00:00"


def team(name, lead=None, partner=None):
	if not frappe.db.exists("Team", name):
		frappe.get_doc({"doctype": "Team", "team_name": name, "team_lead": lead, "it_partner": partner,
			"active": 1}).insert(ignore_permissions=True)
	return name


class CheckCase(MovementCase):
	def setUp(self):
		super().setUp()
		for user in (H1, H2, OUTSIDER):
			make_user(user)
		make_user(LEAD, "Inventory Team Lead")
		make_user(MANAGER, "Inventory Manager")
		make_user(SUMMARY)
		make_user(CLERK_USER, "Inventory Clerk")
		team(TEAM_A, lead=LEAD, partner=H1)  # H1 works in team A (as its IT partner), LEAD leads it
		team(TEAM_B, partner=H2)
		for field, value in {"check_mode": "Both", "weekly_check_day": "Friday", "weekly_check_open": "15:00:00",
				"weekly_check_deadline": "18:00:00", "weekly_reminder_day": "Saturday",
				"weekly_reminder_time": "09:00:00", "weekly_escalate_day": "Monday", "weekly_escalate_time": "10:00:00",
				"spot_checks_per_team": 2, "ack_reminder_hours": 24, "alerts_to_role": "Inventory Manager",
				"take_out_return_by": "10:00:00", "inactive_line_warning_days": 30,
				"expense_approval_threshold": 10**12, "receipt_required_above": 10**12}.items():
			frappe.db.set_single_value("Inventory Settings", field, value)
		s = frappe.get_single("Inventory Settings")
		s.set("weekly_summary_to", [{"user": SUMMARY}])
		s.save(ignore_permissions=True)
		frappe.clear_messages()
		self.rng = patch.object(weekly, "rng", random.Random(7))
		self.rng.start()
		self.addCleanup(self.rng.stop)

	def held(self, user, team_name, n=1, **kw):
		names = []
		for _i in range(n):
			name = make_asset(**kw).name
			force(ASSET, name, status="Issued", holder_type="Person", holder=user, team=team_name)
			names.append(name)
		return names

	def run_job(self, job, when):
		"""Run `job` at `when`, a Kampala wall time (UTC+3, no daylight saving), whatever the site's zone."""
		with frozen(when + "+03:00"):
			job(weekly.now())

	def check_of(self, user, week=WEEK):
		name = frappe.db.get_value("Weekly Check", {"holder": user, "week_start": week})
		return frappe.get_doc("Weekly Check", name) if name else None

	def notes(self, user, contains=""):
		return frappe.get_all("Notification Log", filters={"for_user": user, "subject": ["like", f"%{contains}%"]},
			pluck="subject")


class TestWeeklyCheck(CheckCase):
	def test_created_once_at_the_right_moment(self):
		mine = self.held(H1, TEAM_A, 2)
		line = make_line("0772400101").name
		force(LINE, line, status="Active", holder_type="Person", holder=H1, team=TEAM_A)
		self.run_job(schedulers.open_weekly_checks, "2026-12-11 14:59:00")  # a minute early
		self.assertIsNone(self.check_of(H1))
		self.run_job(schedulers.open_weekly_checks, "2026-12-10 15:30:00")  # wrong day
		self.assertIsNone(self.check_of(H1))
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		self.run_job(schedulers.open_weekly_checks, "2026-12-11 15:15:00")  # the next run does nothing new
		check = self.check_of(H1)
		self.assertEqual(frappe.db.count("Weekly Check", {"holder": H1}), 1)
		self.assertEqual(sorted((r.item_type, r.item) for r in check.rows),
			sorted([(ASSET, n) for n in mine] + [(LINE, line)]))
		self.assertEqual((check.status, check.team, str(check.week_start)), ("Pending", TEAM_A, str(WEEK)))
		self.assertEqual(len(self.notes(H1, "weekly device check is open")), 1)

	def test_unique_per_holder_and_week(self):
		self.held(H1, TEAM_A)
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		self.assertRefused(checks.create, H1, WEEK, [])

	def test_team_held_items_go_to_the_lead_and_lost_items_are_left_out(self):
		team_item = make_asset().name
		force(ASSET, team_item, status="Issued", holder_type="Team", team=TEAM_A)
		gone = self.held(H1, TEAM_A)[0]
		force(ASSET, gone, status="Lost or stolen")
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		self.assertEqual([r.item for r in self.check_of(LEAD).rows], [team_item])
		self.assertIsNone(self.check_of(H1))

	def test_only_the_holder_submits(self):
		asset = self.held(H1, TEAM_A)[0]
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		check = self.check_of(H1)
		answers = [{"item": asset, "answer": "With me, working"}]
		self.assertRefused(as_user, OUTSIDER, checks.submit_check, check.name, answers, "/files/p.jpg")
		self.assertRefused(as_user, MANAGER, checks.submit_check, check.name, answers, "/files/p.jpg")
		self.assertRefused(as_user, H1, checks.submit_check, check.name, answers, None, contains="photo")
		self.assertEqual(as_user(H1, checks.submit_check, check.name, answers, "/files/p.jpg")["status"], "Confirmed")
		self.assertRefused(as_user, H1, checks.submit_check, check.name, answers, "/files/p.jpg")

	def test_no_photo_needed_in_it_scan_mode(self):
		frappe.db.set_single_value("Inventory Settings", "check_mode", "Both")
		asset = self.held(H1, TEAM_A)[0]
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		frappe.db.set_single_value("Inventory Settings", "check_mode", "IT scan")
		result = as_user(H1, checks.submit_check, self.check_of(H1).name, [{"item": asset, "answer": "With me, working"}])
		self.assertEqual(result["status"], "Confirmed")

	def test_not_with_me_raises_a_draft_report_lost_and_records_stay(self):
		asset, broken = self.held(H1, TEAM_A, 2)
		line = make_line("0772400102").name
		force(LINE, line, status="Active", holder_type="Person", holder=H1, team=TEAM_A)
		before = state(ASSET, asset)
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		check = self.check_of(H1)
		result = as_user(H1, checks.submit_check, check.name, {
			asset: {"answer": "Not with me", "note": "left in a taxi"},
			broken: {"answer": "With me, problem", "note": "cracked"},
			line: {"answer": "With me, working", "sim_where_recorded": 1, "whatsapp_running": 0},
		}, "/files/p.jpg")
		self.assertEqual(result["status"], "Has issues")
		draft = frappe.get_all("Inventory Movement", filters={"source_name": check.name},
			fields=["movement_type", "docstatus", "source_doctype"])
		self.assertEqual([(d.movement_type, d.docstatus, d.source_doctype) for d in draft],
			[("Report lost", 0, "Weekly Check")])
		self.assertEqual(state(ASSET, asset), before)  # a check never changes records
		todos = frappe.get_all("ToDo", filters={"role": "Inventory Clerk", "reference_name": ["in", [broken, line]],
			"description": ["like", f"%{check.name}%"]}, pluck="reference_name")
		self.assertEqual(sorted(todos), sorted([broken, line]))

	def test_reminder_only_to_pending(self):
		a1, a2 = self.held(H1, TEAM_A)[0], self.held(H2, TEAM_B)[0]
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		as_user(H2, checks.submit_check, self.check_of(H2).name, [{"item": a2, "answer": "With me, working"}],
			"/files/p.jpg")
		self.run_job(schedulers.remind_weekly_checks, "2026-12-12 08:45:00")  # too early
		self.assertEqual(self.notes(H1, "Reminder"), [])
		self.run_job(schedulers.remind_weekly_checks, SAT_REMIND)
		self.run_job(schedulers.remind_weekly_checks, "2026-12-12 09:15:00")
		self.assertEqual(len(self.notes(H1, "Reminder")), 1)
		self.assertEqual(self.notes(H2, "Reminder"), [])
		self.assertTrue(a1)

	def test_escalation_marks_missed_notifies_and_late_submit_still_works(self):
		asset = self.held(H1, TEAM_A)[0]
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		self.run_job(schedulers.escalate_weekly_checks, MON_ESCALATE)
		self.run_job(schedulers.escalate_weekly_checks, "2026-12-14 10:15:00")
		check = self.check_of(H1)
		self.assertEqual(check.status, "Missed")
		for user in (MANAGER, SUMMARY):
			got = self.notes(user, "weekly checks were missed")
			self.assertEqual(len(got), 1)
			self.assertIn(H1, got[0])
		answers = [{"item": asset, "answer": "With me, working"}]
		with frozen("2026-12-15 09:00:00"):
			self.assertEqual(as_user(H1, checks.submit_check, check.name, answers, "/files/p.jpg")["status"],
				"Submitted late")

	def test_late_submit_closes_when_next_week_opens(self):
		asset = self.held(H1, TEAM_A)[0]
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		self.run_job(schedulers.escalate_weekly_checks, MON_ESCALATE)
		with frozen(NEXT_FRI_OPEN):
			self.assertRefused(as_user, H1, checks.submit_check, self.check_of(H1).name,
				[{"item": asset, "answer": "With me, working"}], "/files/p.jpg", contains="closed")

	def test_did_not_run_alert_once_per_week(self):
		self.held(H1, TEAM_A)
		self.run_job(schedulers.escalate_weekly_checks, MON_ESCALATE)  # nothing was opened that Friday
		self.run_job(schedulers.escalate_weekly_checks, "2026-12-14 11:00:00")
		self.assertEqual(len(self.notes(MANAGER, "did not run")), 1)

	def test_lead_verify_only_by_the_right_lead_after_submit(self):
		asset = self.held(H1, TEAM_A)[0]
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		check = self.check_of(H1)
		self.assertRefused(as_user, LEAD, checks.lead_verify, check.name, contains="not submitted")
		as_user(H1, checks.submit_check, check.name, [{"item": asset, "answer": "With me, working"}], "/files/p.jpg")
		for user in (OUTSIDER, H1, MANAGER):
			self.assertRefused(as_user, user, checks.lead_verify, check.name)
		as_user(LEAD, checks.lead_verify, check.name)
		check.reload()
		self.assertEqual(check.lead_verified_by, LEAD)
		self.assertRefused(as_user, LEAD, checks.lead_verify, check.name, contains="Already")

	def test_holders_and_leads_read_only_their_checks(self):
		self.held(H1, TEAM_A)
		self.held(H2, TEAM_B)
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		seen = lambda user: sorted(as_user(user, frappe.get_list, "Weekly Check", pluck="holder"))  # noqa: E731
		self.assertEqual(seen(H1), [H1])
		self.assertIn(H1, seen(LEAD))
		self.assertNotIn(H2, seen(LEAD))
		self.assertNotIn(H1, seen(H2))
		check = self.check_of(H1)
		self.assertFalse(as_user(H2, frappe.has_permission, "Weekly Check", "read", check))
		self.assertFalse(as_user(H1, frappe.has_permission, "Weekly Check", "write", check))

	def test_checks_cannot_be_made_or_edited_by_hand(self):
		asset = self.held(H1, TEAM_A)[0]
		self.assertRefused(lambda: frappe.get_doc({"doctype": "Weekly Check", "week_start": WEEK, "holder": H1,
			"rows": [{"item_type": ASSET, "item": asset}]}).insert())
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		check = self.check_of(H1)
		check.status = "Confirmed"
		self.assertRefused(check.save)


class TestStockCount(CheckCase):
	def test_spot_count_picks_n_per_team_and_differs_week_to_week(self):
		self.held(H1, TEAM_A, 5)
		self.held(H2, TEAM_B, 1)
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		spots = {c.team: c.name for c in frappe.get_all("Stock Count", filters={"count_type": "Weekly spot",
			"week_start": WEEK, "team": ["in", [TEAM_A, TEAM_B]]}, fields=["team", "name"])}
		first = [r.item for r in frappe.get_doc("Stock Count", spots[TEAM_A]).rows]
		self.assertEqual(len(first), 2)
		self.assertEqual(len(frappe.get_doc("Stock Count", spots[TEAM_B]).rows), 1)  # fewer than N held
		self.run_job(schedulers.open_weekly_checks, "2026-12-11 15:15:00")
		self.assertEqual(frappe.db.count("Stock Count", {"team": TEAM_A, "week_start": WEEK}), 1)
		self.run_job(schedulers.open_weekly_checks, NEXT_FRI_OPEN)
		second = [r.item for r in frappe.get_doc("Stock Count", frappe.db.get_value("Stock Count",
			{"team": TEAM_A, "week_start": add_days(WEEK, 7)})).rows]
		self.assertEqual(len(second), 2)
		self.assertFalse(set(first) & set(second))  # 5 items: last week's picks are avoided

	def test_scan_by_tag_imei_and_number_and_unexpected(self):
		asset = self.held(H1, TEAM_A, imei_1="356938035643809")[0]
		line = make_line("0772400103").name
		force(LINE, line, status="Active", holder_type="Person", holder=H1, team=TEAM_A)
		stranger = make_asset().name
		count = as_user(CLERK_USER, counts.create_count, "Monthly team", TEAM_A)
		self.assertEqual(as_user(CLERK_USER, counts.scan, count, asset.lower())["result"], "Found")
		self.assertTrue(as_user(CLERK_USER, counts.scan, count, "356938035643809")["already"])
		self.assertEqual(as_user(CLERK_USER, counts.scan, count, "0772 400 103")["item"], line)
		self.assertEqual(as_user(CLERK_USER, counts.scan, count, stranger)["result"], "Unexpected")
		self.assertRefused(as_user, CLERK_USER, counts.scan, count, "nothing-like-this", contains="Nothing matches")
		self.assertRefused(as_user, H1, counts.scan, count, asset)
		self.assertRefused(as_user, H1, counts.create_count, "Line check")

	def test_submit_needs_notes_and_never_changes_records(self):
		found, missing, broken = self.held(H1, TEAM_A, 3)
		in_store = make_asset().name
		force(ASSET, in_store, team=TEAM_A)
		before = {n: state(ASSET, n) for n in (found, missing, broken, in_store)}
		doc = frappe.get_doc("Stock Count", as_user(CLERK_USER, counts.create_count, "Monthly team", TEAM_A))
		for code in (found, broken, in_store):
			as_user(CLERK_USER, counts.scan, doc.name, code)
		doc.reload()
		for row in doc.rows:
			if row.item in (broken, in_store):
				row.condition = "Damaged"
		doc.save()
		self.assertRefused(doc.submit, contains="note")
		doc.reload()
		for row in doc.rows:
			if row.result in ("Missing", "Problem"):
				row.note = "checked"
		doc.save()
		doc.submit()
		self.assertEqual({n: state(ASSET, n) for n in before}, before)
		drafts = {(m.movement_type, m.item) for m in frappe.db.sql("""select m.movement_type, i.item
			from `tabInventory Movement` m join `tabInventory Movement Item` i on i.parent = m.name
			where m.source_name = %s and m.docstatus = 0""", doc.name, as_dict=True)}
		self.assertEqual(drafts, {("Report lost", missing), ("Fault found", in_store)})
		self.assertTrue(frappe.db.exists("ToDo", {"reference_name": broken, "description": ["like", f"%{doc.name}%"]}))


class TestAlerts(CheckCase):
	def test_ack_reminder_once_to_the_creator(self):
		asset = make_asset().name
		with frozen("2026-12-09 09:00:00"):
			mov = move("Issue", [asset], to_holder_type="Person", to_user=H1).name
		self.run_job(schedulers.ack_reminders, "2026-12-10 08:00:00")  # 23 hours
		self.assertEqual(self.notes("Administrator", f"acknowledged {mov}"), [])
		self.run_job(schedulers.ack_reminders, "2026-12-10 09:15:00")
		self.run_job(schedulers.ack_reminders, "2026-12-10 12:00:00")
		self.assertEqual(len(self.notes("Administrator", f"acknowledged {mov}")), 1)
		self.assertTrue(frappe.db.exists("Inventory Alert Log", {"key": f"ack:{mov}"}))

	def test_take_out_overdue_sets_and_check_in_clears(self):
		asset = make_asset().name
		move("Issue", [asset], to_holder_type="Person", to_user=H1)
		with frozen("2026-12-09 17:00:00"):
			move("Take out", [asset])
		self.run_job(schedulers.take_out_overdue, "2026-12-10 09:45:00")
		self.assertEqual(frappe.db.get_value(ASSET, asset, "out_overdue"), 0)
		self.run_job(schedulers.take_out_overdue, "2026-12-10 10:00:00")
		self.run_job(schedulers.take_out_overdue, "2026-12-10 11:00:00")
		self.assertEqual(frappe.db.get_value(ASSET, asset, ["out_overdue", "status"]), (1, "Issued"))
		self.assertEqual(len(self.notes(MANAGER, f"{asset} was taken out")), 1)
		self.assertEqual(len(self.notes(CLERK_USER, f"{asset} was taken out")), 1)
		self.assertTrue(frappe.db.exists("Inventory Alert Log", {"key": f"takeout:{asset}:2026-12-09"}))
		move("Check in", [asset])
		self.assertEqual(frappe.db.get_value(ASSET, asset, "out_overdue"), 0)

	def test_schedule_is_kampala_time_whatever_the_site_zone(self):
		"""Settings times are Kampala times: the check opens at 15:00 Kampala (12:00 UTC) on a Johannesburg
		site as on a Kampala one, without System Settings being changed."""
		self.held(H1, TEAM_A)

		@contextmanager
		def zone(name):
			settings = frappe.get_cached_doc("System Settings").as_dict()
			settings.time_zone = name
			frappe.local.system_settings = settings
			try:
				yield
			finally:
				frappe.local.system_settings = None

		for name in ("Africa/Johannesburg", "Africa/Kampala"):
			with self.subTest(zone=name):
				with zone(name), frozen("2026-12-11 11:59:00+00:00"):  # 14:59 Kampala
					schedulers.open_weekly_checks(weekly.now())
				self.assertIsNone(self.check_of(H1))
				with zone(name), frozen("2026-12-11 12:00:00+00:00"):  # 15:00 Kampala
					schedulers.open_weekly_checks(weekly.now())
				self.assertIsNotNone(self.check_of(H1))
				frappe.delete_doc("Weekly Check", self.check_of(H1).name, force=True, ignore_permissions=True)

	def test_settings_show_kampala_and_site_times(self):
		from vertex_inventory.vertex_inventory.doctype.inventory_settings.inventory_settings import schedule_times

		zone = frappe.utils.get_system_timezone()
		d = schedule_times()
		self.assertIn("Kampala", d["note"])
		if zone == "Africa/Johannesburg":  # the test site: an hour behind Kampala
			opens = next(t for t in d["times"] if t["field"] == "weekly_check_open")
			self.assertEqual((opens["kampala"], opens["site"]), ("15:00", "14:00"))

	def test_overdue_repair_once(self):
		asset = make_asset().name
		frappe.get_doc({"doctype": "Inventory Supplier", "supplier_name": "_Test Inv Wk Fixer"}).insert(
			ignore_if_duplicate=True) if not frappe.db.exists("Inventory Supplier", "_Test Inv Wk Fixer") else None
		repair = frappe.get_doc({"doctype": "Repair Job", "asset": asset, "repairer": "_Test Inv Wk Fixer",
			"fault": "Screen", "expected_return": "2026-12-08"}).insert()
		frappe.db.set_value("Repair Job", repair.name, {"status": "Open", "send_movement": "X"},
			update_modified=False)
		self.run_job(schedulers.repairs_overdue, "2026-12-08 12:00:00")
		self.assertEqual(self.notes(MANAGER, repair.name), [])
		self.run_job(schedulers.repairs_overdue, "2026-12-09 12:00:00")
		self.run_job(schedulers.repairs_overdue, "2026-12-10 12:00:00")
		self.assertEqual(len(self.notes(MANAGER, repair.name)), 1)

	def test_line_at_risk_after_the_window_and_airtime_clears_it(self):
		line = make_line("0772400104").name
		force(LINE, line, status="Active", holder_type="Person", holder=H1, last_top_up="2026-11-01")
		self.run_job(schedulers.lines_at_risk, "2026-11-30 12:00:00")  # 29 days
		self.assertEqual(frappe.db.get_value(LINE, line, "status"), "Active")
		self.run_job(schedulers.lines_at_risk, "2026-12-02 12:00:00")
		self.run_job(schedulers.lines_at_risk, "2026-12-02 12:15:00")
		self.assertEqual(frappe.db.get_value(LINE, line, "status"), "At risk")
		self.assertEqual(frappe.db.count("Inventory Movement", {"movement_type": "Mark at risk", "docstatus": 1,
			"name": ["in", frappe.get_all("Inventory Movement Item", filters={"item": line}, pluck="parent")]}), 1)
		self.assertEqual(len(self.notes(MANAGER, f"Line {line} is at risk")), 1)
		exp = expense("Airtime", line=line, currency="UGX", expense_date="2026-12-02")
		self.assertEqual(frappe.db.get_value(LINE, line, "status"), "Active")
		exp.cancel()
		self.assertEqual(frappe.db.get_value(LINE, line, "status"), "Active")  # cancelling does not re-mark

	def test_never_topped_up_line_counts_from_creation(self):
		with frozen("2026-10-01 12:00:00"):
			line = make_line("0772400105").name
		force(LINE, line, status="Off")
		self.run_job(schedulers.lines_at_risk, "2026-12-02 12:00:00")
		self.assertEqual(frappe.db.get_value(LINE, line, "status"), "At risk")
		expense("Airtime", line=line, currency="UGX", expense_date="2026-12-03")
		self.assertEqual(frappe.db.get_value(LINE, line, "status"), "Off")  # back to what it was

	def test_mark_at_risk_is_system_only(self):
		line = make_line("0772400106").name
		force(LINE, line, status="Active")
		self.assertRefused(move, "Mark at risk", [line], contains="only by the system")
		self.assertRefused(move, "Clear at risk", [line], contains="only by the system")

	def test_reorder_alert_once_a_week(self):
		from vertex_inventory.tests.utils import bulk_item, location

		item = bulk_item("_Test Inv Wk Cable")
		frappe.db.set_value("Bulk Item", item, "reorder_level", 10)
		move("Add stock", [{"item": item, "qty": 4}], to_location=location("_Test Inv Wk Store"))
		self.run_job(schedulers.reorder_alerts, "2026-12-09 12:00:00")
		self.run_job(schedulers.reorder_alerts, "2026-12-10 12:00:00")
		self.assertEqual(len(self.notes(MANAGER, f"{item} is low")), 1)
		self.run_job(schedulers.reorder_alerts, "2026-12-15 12:00:00")  # a new week
		self.assertEqual(len(self.notes(MANAGER, f"{item} is low")), 2)

	def test_weekly_summary_content(self):
		asset = self.held(H1, TEAM_A)[0]
		self.held(H2, TEAM_B)
		self.run_job(schedulers.open_weekly_checks, FRI_OPEN)
		as_user(H1, checks.submit_check, self.check_of(H1).name, [{"item": asset, "answer": "With me, working"}],
			"/files/p.jpg")
		as_user(LEAD, checks.lead_verify, self.check_of(H1).name)
		self.run_job(schedulers.escalate_weekly_checks, MON_ESCALATE)
		data = schedulers.summary_data(WEEK)
		a, b = data["teams"][TEAM_A], data["teams"][TEAM_B]
		self.assertEqual((a["held"], a["confirmed"], a["verified"], a["missed"]), (1, 1, 1, 0))
		self.assertEqual((b["held"], b["confirmed"], b["missed"]), (1, 0, 1))
		self.run_job(schedulers.weekly_summary, MON_ESCALATE)
		self.run_job(schedulers.weekly_summary, "2026-12-14 11:00:00")
		got = frappe.get_all("Notification Log", filters={"for_user": SUMMARY, "subject": ["like", "%summary%"]},
			fields=["subject", "email_content"])
		self.assertEqual(len(got), 1)
		self.assertIn(TEAM_A, got[0].email_content)
		self.assertIn("UGX", got[0].email_content)

	def test_no_email_account_no_crash(self):
		with patch.object(alerts, "email_enabled", return_value=False), patch.object(frappe, "sendmail") as send:
			alerts.notify([MANAGER], "hello")
		send.assert_not_called()
		with patch.object(alerts, "email_enabled", return_value=True), patch.object(frappe, "sendmail",
				side_effect=Exception("smtp down")):
			alerts.notify([MANAGER], "still fine")  # a broken mail server never breaks a job
		self.assertEqual(len(self.notes(MANAGER, "still fine")), 1)

	def test_run_dispatcher_survives_a_failing_job(self):
		def boom(now):
			raise Exception("boom")

		with patch.object(frappe.db, "commit"), patch.object(frappe.db, "rollback"), \
				patch.object(schedulers, "ack_reminders", boom), \
				patch.object(frappe, "log_error") as logged, frozen("2026-12-09 12:00:00"):
			schedulers.run()
		self.assertTrue(logged.called)

	def test_claim_is_once(self):
		self.assertTrue(alerts.claim("test:once", "Test"))
		self.assertFalse(alerts.claim("test:once", "Test"))


class TestHardening(CheckCase):
	def test_stock_count_rows_cannot_be_faked_by_hand(self):
		asset = self.held(H1, TEAM_A)[0]
		stranger = make_asset().name
		doc = frappe.get_doc("Stock Count", as_user(CLERK_USER, counts.create_count, "Monthly team", TEAM_A))
		row = doc.rows[0]
		row.expected_holder, row.scanned_by = OUTSIDER, OUTSIDER
		doc.append("rows", {"item_type": ASSET, "item": stranger, "expected": 1, "found": 1})
		doc.save()
		doc.reload()
		self.assertEqual((doc.rows[0].expected_holder, doc.rows[0].scanned_by), (H1, None))
		self.assertEqual((doc.rows[1].expected, doc.rows[1].result), (0, "Unexpected"))
		self.assertEqual(doc.rows[0].item, asset)
		hand = frappe.get_doc({"doctype": "Stock Count", "count_type": "Line check",
			"rows": [{"item_type": ASSET, "item": stranger, "expected": 1}]}).insert()
		self.assertEqual(hand.rows[0].expected, 0)

	def test_count_day_needs_file_read_permission(self):
		from vertex_inventory import count_day
		from vertex_inventory.tests.utils import MANAGER_USER

		make_user(MANAGER_USER, "Inventory Manager")
		url = frappe.get_doc({"doctype": "File", "file_name": "other.csv", "is_private": 1,
			"content": "category\n"}).insert().file_url  # Administrator's private file
		self.assertRefused(as_user, MANAGER_USER, count_day.dry_run, "assets", url)
