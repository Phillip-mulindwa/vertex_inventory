# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""The Desk pages' server side: who may call what, and that actions go through movements."""

import frappe

from vertex_inventory import screens
from vertex_inventory.movement_rules import ASSET, LINE
from vertex_inventory.tests.test_checks import FRI_OPEN, H1, H2, LEAD, OUTSIDER, TEAM_A, CheckCase
from vertex_inventory.tests.test_finance import as_user
from vertex_inventory import schedulers, weekly
from vertex_inventory.tests.utils import (
	APPROVER_USER, CLERK_USER, force, frozen, laptops, make_asset, make_line, make_user, move, phones, state,
)


class TestITDesk(CheckCase):
	def test_lookup_by_tag_imei_and_number_with_actions(self):
		asset = make_asset(imei_1="356938035643809").name
		line = make_line("0772500101").name
		card = as_user(CLERK_USER, screens.lookup, "356938035643809")
		self.assertEqual((card["name"], card["status"]), (asset, "In store"))
		self.assertIn("Issue", [a["type"] for a in card["actions"]])
		self.assertNotIn("Return", [a["type"] for a in card["actions"]])  # not held
		self.assertEqual(as_user(CLERK_USER, screens.lookup, "0772 500 101")["name"], line)
		missing = as_user(CLERK_USER, screens.lookup, "zzz-nothing")  # an answer, not an error
		self.assertTrue(missing["not_found"])
		self.assertIn("zzz-nothing", missing["message"])

	def test_only_staff_use_the_desk(self):
		asset = make_asset().name
		for fn, args in ((screens.lookup, (asset,)), (screens.item_card, (ASSET, asset)), (screens.desk_panels, ()),
				(screens.act, ("Issue", ASSET, asset, {"to_holder_type": "Person", "to_user": H1})), (screens.kits, ()),
				(screens.search, ("VTX",))):
			with self.subTest(fn=fn.__name__):
				self.assertRefused(as_user, H1, fn, *args)
				self.assertRefused(as_user, APPROVER_USER, fn, *args)

	def test_act_issue_and_card_shows_sim_and_history(self):
		asset = make_asset().name
		line = make_line("0772500102").name
		r = as_user(CLERK_USER, screens.act, "Issue", ASSET, asset, {"to_holder_type": "Person", "to_user": H1})
		self.assertEqual(r["docstatus"], 1)
		self.assertEqual(state(ASSET, asset)["holder"], H1)
		as_user(CLERK_USER, screens.act, "Insert SIM", LINE, line, {"device": asset, "slot": "Slot 1"})
		card = as_user(CLERK_USER, screens.item_card, ASSET, asset)
		self.assertEqual([s["name"] for s in card["sims"]], [line])
		self.assertEqual(card["history"][0]["movement_type"], "Issue")
		self.assertIn("Return", [a["type"] for a in card["actions"]])

	def test_act_refuses_types_not_on_the_desk_and_engine_rules_hold(self):
		asset = make_asset().name
		self.assertRefused(as_user, CLERK_USER, screens.act, "Mark at risk", ASSET, asset, {})
		self.assertRefused(as_user, CLERK_USER, screens.act, "Return", ASSET, asset, {"condition": "Good"})

	def test_retire_goes_for_approval_and_repair_makes_a_job(self):
		asset = make_asset(category=laptops()).name
		force(ASSET, asset, status="Needs check")
		r = as_user(CLERK_USER, screens.act, "Retire", ASSET, asset, {"reason": "Old", "data_wiped": 1})
		self.assertEqual(r["docstatus"], 0)
		self.assertTrue(any(a["name"] == r["movement"] for a in screens.waiting_approvals(APPROVER_USER)))
		frappe.get_doc({"doctype": "Inventory Supplier", "supplier_name": "_Test Inv Desk Fixer"}).insert()
		r = as_user(CLERK_USER, screens.act, "Send to repair", ASSET, asset,
			{"repairer": "_Test Inv Desk Fixer", "fault": "Screen", "expected_return_date": "2026-12-20"})
		self.assertEqual(state(ASSET, asset)["status"], "In repair")
		self.assertEqual(frappe.db.get_value("Repair Job", r["repair_job"], "send_movement"), r["movement"])

	def test_kit_issue_draft_then_submit(self):
		kit = frappe.get_doc({"doctype": "Kit Template", "kit_name": "_Test Inv Desk Kit",
			"lines": [{"category": phones(), "qty": 1}]}).insert()
		make_asset()
		from vertex_inventory.vertex_inventory.doctype.inventory_movement.inventory_movement import make_kit_issue

		r = as_user(CLERK_USER, make_kit_issue, H1, kit.name)
		self.assertEqual(as_user(CLERK_USER, screens.submit_draft, r["movement"])["docstatus"], 1)
		self.assertRefused(as_user, CLERK_USER, screens.submit_draft, r["movement"])

	def test_panels(self):
		asset = make_asset().name
		force(ASSET, asset, status="Needs check")
		panels = as_user(CLERK_USER, screens.desk_panels)
		self.assertIn(asset, [a["name"] for a in panels["todos"]["needs_check"]])
		self.assertTrue(set(panels) >= {"free", "bulk", "todos"})


class TestMyItems(CheckCase):
	def test_my_items_acks_and_weekly_check(self):
		asset = make_asset().name
		move("Issue", [asset], to_holder_type="Person", to_user=H1)
		with frozen(FRI_OPEN):
			schedulers.open_weekly_checks(weekly.now())
		mine = as_user(H1, screens.my_items)
		self.assertEqual([i["name"] for i in mine["items"]], [asset])
		self.assertEqual(sorted(mine["items"][0]["actions"]), ["Report lost", "Take out"])
		self.assertEqual(len(mine["acks"]), 1)
		self.assertEqual([r["item"] for r in mine["check"]["rows"]], [asset])
		self.assertEqual(as_user(H2, screens.my_items)["items"], [])

	def test_self_service_only_for_own_items(self):
		asset = make_asset().name
		move("Issue", [asset], to_holder_type="Person", to_user=H1)
		self.assertRefused(as_user, H2, screens.self_service, "Take out", ASSET, asset)
		self.assertRefused(as_user, H1, screens.self_service, "Return", ASSET, asset)
		self.assertRefused(as_user, H1, screens.self_service, "Report line lost", ASSET, asset)
		as_user(H1, screens.self_service, "Take out", ASSET, asset)
		self.assertEqual(state(ASSET, asset)["out_overnight"], 1)
		as_user(H1, screens.self_service, "Report lost", ASSET, asset, "Stolen")
		self.assertEqual(state(ASSET, asset)["status"], "Lost or stolen")

	def test_report_problem_makes_an_it_todo(self):
		asset = make_asset().name
		move("Issue", [asset], to_holder_type="Person", to_user=H1)
		self.assertRefused(as_user, H2, screens.report_problem, ASSET, asset, "broken")
		self.assertRefused(as_user, H1, screens.report_problem, ASSET, asset, "  ")
		as_user(H1, screens.report_problem, ASSET, asset, "Screen cracked")
		self.assertTrue(frappe.db.exists("ToDo", {"reference_name": asset, "role": "Inventory Clerk",
			"description": ["like", "%Screen cracked%"]}))


class TestTeamKitAndOverview(CheckCase):
	def test_team_kit_for_the_lead_only(self):
		kit = frappe.get_doc({"doctype": "Kit Template", "kit_name": "_Test Inv Lead Kit",
			"lines": [{"category": phones(), "qty": 2}]}).insert()
		frappe.db.set_single_value("Inventory Settings", "lead_kit", kit.name)
		self.held(H1, TEAM_A)  # H1 is team A's IT partner: one phone of the two
		data = as_user(LEAD, screens.team_kit)
		self.assertEqual(data["team"], TEAM_A)
		self.assertEqual(weekly.DAYS[data["check_day"].weekday()], weekly.settings().weekly_check_day)
		self.assertEqual(weekly.week_start(data["check_day"]), data["week_start"])
		row = next(m for m in data["members"] if m["user"] == H1)
		self.assertEqual(row["gaps"], {phones(): 1})
		self.assertRefused(as_user, OUTSIDER, screens.team_kit)
		self.assertRefused(as_user, LEAD, screens.team_kit, "_Test Inv Wk Team B")
		self.assertEqual(as_user(CLERK_USER, screens.team_kit, "_Test Inv Wk Team B")["team"], "_Test Inv Wk Team B")

	def test_overview_and_approvals_for_managers_and_approvers(self):
		make_user(APPROVER_USER, "Inventory Approver")
		for user in (H1, CLERK_USER, LEAD):
			self.assertRefused(as_user, user, screens.overview)
		self.assertRefused(as_user, CLERK_USER, screens.approvals)
		data = as_user(APPROVER_USER, screens.overview)
		self.assertTrue(set(data) >= {"assets", "lines", "active_value_ugx", "teams", "approvals"})
		asset = make_asset().name
		force(ASSET, asset, status="Needs check")
		draft = as_user(CLERK_USER, screens.act, "Retire", ASSET, asset, {"reason": "Old"})["movement"]
		row = next(a for a in as_user(APPROVER_USER, screens.approvals) if a["name"] == draft)
		self.assertTrue(row["can_approve"])
		mine = next(a for a in as_user(CLERK_USER, screens.waiting_approvals) if a["name"] == draft)
		self.assertFalse(mine["can_approve"])
