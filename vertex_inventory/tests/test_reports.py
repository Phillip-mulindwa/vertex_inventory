# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Every report runs through Frappe's report runner; money reports and export are gated."""

import frappe
from frappe.desk.query_report import run
from frappe.utils import add_days, today

from vertex_inventory.movement_rules import ASSET, LINE
from vertex_inventory.tests.test_checks import FRI_OPEN, H1, TEAM_A, CheckCase
from vertex_inventory.tests.test_finance import BIG, as_user, expense, settings
from vertex_inventory.tests.utils import (
	APPROVER_USER, CLERK_USER, MANAGER_USER, force, make_asset, make_line, make_user, move, phones,
)

ALL = ("Who Holds What", "Line Register", "Kit Gaps", "Warranty and Age", "Repair History", "Weekly Accountability")
MONEY = ("Losses and Write-offs", "Cost of Ownership", "Spend by Month and Category", "Spend by Team and Person",
	"Airtime per Line", "Supplier Totals")


def rows(report, user=MANAGER_USER, **filters):
	return as_user(user, run, report, filters)["result"]


class TestReports(CheckCase):
	def setUp(self):
		super().setUp()
		make_user(MANAGER_USER, "Inventory Manager")
		make_user(APPROVER_USER, "Inventory Approver")
		settings(expense_approval_threshold=BIG, receipt_required_above=BIG)

	def test_every_report_runs_for_a_manager(self):
		for report in ALL + MONEY:
			with self.subTest(report=report):
				self.assertIsInstance(rows(report), list)
		self.assertEqual(rows("Item History"), [])  # needs an item

	def test_money_reports_for_managers_and_approvers_only(self):
		for report in MONEY:
			with self.subTest(report=report):
				self.assertIsInstance(rows(report, APPROVER_USER), list)
				self.assertRefused(rows, report, CLERK_USER)
				self.assertRefused(rows, report, H1)
		for report in ALL:
			self.assertIsInstance(rows(report, CLERK_USER), list)

	def test_only_managers_export(self):
		for report in ALL + MONEY + ("Item History",):
			ref = frappe.db.get_value("Report", report, "ref_doctype")
			with self.subTest(report=report):
				self.assertTrue(as_user(MANAGER_USER, frappe.permissions.can_export, ref))
				self.assertFalse(as_user(APPROVER_USER, frappe.permissions.can_export, ref))
				self.assertFalse(as_user(CLERK_USER, frappe.permissions.can_export, ref))

	def test_who_holds_what_and_item_history(self):
		asset = make_asset(model="Galaxy").name
		move("Issue", [asset], to_holder_type="Person", to_user=H1)
		got = [r for r in rows("Who Holds What", holder=H1) if r["item"] == asset]
		self.assertEqual((got[0]["status"], got[0]["what"]), ("Issued", "Test Galaxy"))
		history = rows("Item History", item_type=ASSET, item=asset)
		self.assertEqual([(h["movement_type"], h["from_status"], h["to_status"]) for h in history],
			[("Issue", "In store", "Issued")])

	def test_line_register_shows_accounts_and_phone(self):
		phone = make_asset().name
		line = make_line("0772700101").name
		move("Insert SIM", [{"item_type": LINE, "item": line, "device": phone, "slot": "Slot 2"}])
		frappe.get_doc({"doctype": "Line Account", "line": line, "app": "WhatsApp", "status": "Running",
			"activated_using_person": "Jane"}).insert()
		row = next(r for r in rows("Line Register") if r["name"] == line)
		self.assertEqual((row["phone"], row["accounts"], row["activated_using"]),
			(f"{phone} Slot 2", "WhatsApp (Running)", "Jane"))

	def test_line_register_activated_using_filter(self):
		for number, person in (("0772700103", "Jane Doe"), ("0772700104", "Sam Okello")):
			frappe.get_doc({"doctype": "Line Account", "line": make_line(number).name, "app": "WhatsApp",
				"status": "Running", "activated_using_person": person}).insert()
		got = [r["name"] for r in rows("Line Register", activated_using="jane") if r["name"].endswith(("103", "104"))]
		self.assertEqual(got, ["+256772700103"])

	def test_kit_gaps(self):
		kit = frappe.get_doc({"doctype": "Kit Template", "kit_name": "_Test Inv Report Kit",
			"lines": [{"category": phones(), "qty": 3}]}).insert()
		frappe.db.set_single_value("Inventory Settings", "lead_kit", kit.name)
		self.held(H1, TEAM_A)
		got = [r for r in rows("Kit Gaps", team=TEAM_A) if r["user"] == H1]
		self.assertEqual((got[0]["held"], got[0]["short"]), (1, 2))

	def test_losses_cost_and_airtime_flags(self):
		asset = make_asset().name
		move("Issue", [asset], to_holder_type="Person", to_user=H1)
		expense("Repair", asset=asset, amount=40000, currency="UGX")
		move("Report lost", [asset], reason="Stolen")
		lost = [r for r in rows("Losses and Write-offs") if r["item"] == asset]
		self.assertEqual((lost[0]["holder"], lost[0]["value_ugx"]), (H1, 40000))
		cost = next(r for r in rows("Cost of Ownership") if r["asset"] == asset)
		self.assertEqual((cost["repairs_ugx"], cost["total_ugx"]), (40000, 40000))
		line = make_line("0772700102").name  # Off by default
		expense("Airtime", line=line, amount=5000, currency="UGX")
		air = next(r for r in rows("Airtime per Line") if r["line"] == line)
		self.assertEqual(air["airtime_ugx"], 5000)
		self.assertIn("Off", air["flag"])

	def test_spend_reports(self):
		frappe.db.set_value("Team", TEAM_A, "active", 1)
		expense("Accessory", amount=12000, currency="UGX", team=TEAM_A, for_user=H1)
		month = today()[:7]
		spend = [r for r in rows("Spend by Month and Category") if r["month"] == month and r["category"] == "Accessory"]
		self.assertEqual(spend[0]["amount_ugx"], 12000)
		team = [r for r in rows("Spend by Team and Person", team=TEAM_A) if r["person"] == H1]
		self.assertEqual((team[0]["expenses"], team[0]["amount_ugx"]), (1, 12000))

	def test_warranty_window(self):
		soon = make_asset(warranty_until=add_days(today(), 30)).name
		later = make_asset(warranty_until=add_days(today(), 90)).name
		names = [r["name"] for r in rows("Warranty and Age")]
		self.assertIn(soon, names)
		self.assertNotIn(later, names)
		self.assertIn(later, [r["name"] for r in rows("Warranty and Age", days=120)])

	def test_repair_flag_after_three_in_six_months(self):
		asset = make_asset().name
		if not frappe.db.exists("Inventory Supplier", "_Test Inv Report Fixer"):
			frappe.get_doc({"doctype": "Inventory Supplier", "supplier_name": "_Test Inv Report Fixer"}).insert()
		for _i in range(3):
			frappe.get_doc({"doctype": "Repair Job", "asset": asset, "repairer": "_Test Inv Report Fixer",
				"fault": "Screen"}).insert()
		flags = [r["flag"] for r in rows("Repair History") if r["asset"] == asset]
		self.assertEqual(flags[:2], ["", ""])
		self.assertIn("More than 2", flags[2])

	def test_weekly_accountability(self):
		from vertex_inventory import schedulers, weekly
		from vertex_inventory.tests.utils import frozen

		self.held(H1, TEAM_A)
		with frozen(FRI_OPEN):
			schedulers.open_weekly_checks(weekly.now())
		with frozen("2026-12-14 10:00:00"):
			schedulers.escalate_weekly_checks(weekly.now())
			got = [r for r in rows("Weekly Accountability", team=TEAM_A)]
		self.assertEqual((got[0]["total"], got[0]["missed"]), (1, 1))
