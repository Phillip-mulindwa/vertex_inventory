# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Every transition in movement_rules: the allowed ones succeed, the forbidden ones are refused."""

import json

import frappe

from vertex_inventory.movement_rules import ASSET, LINE, RULES, STATE_FIELDS
from vertex_inventory.tests.utils import (
	InventoryTestCase, approve_as, bulk_item, category, force, laptops, location, make_asset, make_line,
	make_team, make_user, move, phones, state, stock,
)

HOLDER = "inv.holder@example.com"
OTHER = "inv.other@example.com"
ASSET_STATUSES = ("Pending approval", "In store", "Issued", "Needs check", "In repair", "Lost or stolen", "Retired")


class MovementCase(InventoryTestCase):
	def setUp(self):
		super().setUp()
		make_user(HOLDER)
		make_user(OTHER)
		self.store = location()
		self.office = frappe.db.get_single_value("Inventory Settings", "default_office_location")
		frappe.get_doc({"doctype": "Inventory Supplier", "supplier_name": "_Test Inv Repairer",
			"supplier_type": "Repairer"}).insert() if not frappe.db.exists(
			"Inventory Supplier", "_Test Inv Repairer") else None

	def assertRefused(self, fn, *args, contains: str = "", **kw):
		"""Refused, and (as a web request would) nothing of the attempt is kept."""
		frappe.db.savepoint("refused")
		with self.assertRaises((frappe.ValidationError, frappe.PermissionError, frappe.DuplicateEntryError)) as ctx:
			fn(*args, **kw)
		frappe.db.rollback(save_point="refused")
		if contains:
			self.assertIn(contains, str(ctx.exception))
		return ctx.exception

	def issued(self, **kw):
		asset = make_asset(**kw).name
		move("Issue", [asset], to_holder_type="Person", to_user=HOLDER)
		return asset

	# a header that satisfies every movement's own requirements, so only the state decides
	def full_header(self, movement_type, name):
		header = {"to_holder_type": "Person", "to_user": OTHER, "to_location": self.store,
			"repairer": "_Test Inv Repairer", "fault": "Screen", "reason": "Test", "data_wiped": 1}
		row = {"item": name, "condition": "Good"}
		return header, row


class TestAssetTransitions(MovementCase):
	def test_every_allowed_asset_transition(self):
		for movement_type, rule in RULES.items():
			if rule.item_type != ASSET:
				continue
			for status in rule.from_status:
				with self.subTest(movement=movement_type, status=status):
					asset = make_asset().name
					force(ASSET, asset, status=status, holder_type="Person" if status == "Issued" else "Store",
						holder=HOLDER if status == "Issued" else None,
						out_overnight=1 if movement_type == "Check in" else 0)
					header, row = self.full_header(movement_type, asset)
					frappe.flags.inventory_system_movement = rule.system_only  # e.g. Count in
					try:
						doc = move(movement_type, [row], submit=False, **header)
						if rule.approval:
							approve_as(doc.name)
							doc.reload()
						doc.submit()
					finally:
						frappe.flags.inventory_system_movement = False
					after = state(ASSET, asset)
					if rule.to_status and movement_type != "Return":
						self.assertEqual(after["status"], rule.to_status)

	def test_every_forbidden_asset_transition(self):
		for movement_type, rule in RULES.items():
			if rule.item_type != ASSET:
				continue
			for status in set(ASSET_STATUSES) - set(rule.from_status):
				with self.subTest(movement=movement_type, status=status):
					asset = make_asset().name
					force(ASSET, asset, status=status)
					header, row = self.full_header(movement_type, asset)
					frappe.flags.inventory_system_movement = rule.system_only
					try:
						doc = move(movement_type, [row], submit=False, **header)
						if rule.approval:
							approve_as(doc.name)
							doc.reload()
						self.assertRefused(doc.submit, contains=f"is {status}. {movement_type} needs it to be")
					finally:
						frappe.flags.inventory_system_movement = False
					self.assertEqual(state(ASSET, asset)["status"], status)

	def test_issue_to_person_sets_team_and_office(self):
		team = make_team("_Test Inv Team M", lead=HOLDER)
		asset = make_asset().name
		move("Issue", [asset], to_holder_type="Person", to_user=HOLDER)
		s = state(ASSET, asset)
		self.assertEqual((s["status"], s["holder_type"], s["holder"], s["team"]), ("Issued", "Person", HOLDER, team))
		self.assertEqual(s["location"], self.office)

	def test_issue_to_team_and_given_location(self):
		team = make_team("_Test Inv Team M")
		asset = make_asset().name
		move("Issue", [asset], to_holder_type="Team", to_team=team, to_location=self.store)
		s = state(ASSET, asset)
		self.assertEqual((s["holder_type"], s["holder"], s["team"], s["location"]), ("Team", None, team, self.store))

	def test_issue_needs_a_recipient(self):
		asset = make_asset().name
		self.assertRefused(move, "Issue", [asset], to_holder_type="Store", contains="Person or a Team")
		self.assertRefused(move, "Issue", [asset], to_holder_type="Person", contains="person")

	def test_return_good_and_damaged(self):
		good, bad = self.issued(), self.issued()
		self.assertRefused(move, "Return", [{"item": good, "condition": "Good"}], contains="location")
		self.assertRefused(move, "Return", [good], to_location=self.store, contains="condition")
		move("Return", [{"item": good, "condition": "Fair"}, {"item": bad, "condition": "Damaged"}],
			to_location=self.store)
		g, b = state(ASSET, good), state(ASSET, bad)
		self.assertEqual((g["status"], g["holder_type"], g["holder"], g["team"], g["location"], g["condition"]),
			("In store", "Store", None, None, self.store, "Fair"))
		self.assertEqual((b["status"], b["condition"]), ("Needs check", "Damaged"))

	def test_return_clears_out_overnight(self):
		asset = self.issued()
		move("Take out", [asset])
		move("Return", [{"item": asset, "condition": "Good"}], to_location=self.store)
		self.assertEqual((state(ASSET, asset)["out_overnight"], state(ASSET, asset)["out_since"]), (0, None))

	def test_transfer(self):
		asset = self.issued()
		self.assertRefused(move, "Transfer", [asset], to_holder_type="Person", to_user=HOLDER,
			contains="already held by")
		move("Take out", [asset])
		self.assertRefused(move, "Transfer", [asset], to_holder_type="Person", to_user=OTHER,
			contains="check it in first")
		move("Check in", [asset])
		move("Transfer", [asset], to_holder_type="Person", to_user=OTHER)
		self.assertEqual(state(ASSET, asset)["holder"], OTHER)

	def test_take_out_and_check_in(self):
		asset = self.issued()
		self.assertRefused(move, "Check in", [asset], contains="not out overnight")
		move("Take out", [asset])
		s = state(ASSET, asset)
		self.assertEqual(s["out_overnight"], 1)
		self.assertTrue(s["out_since"])
		self.assertRefused(move, "Take out", [asset], contains="out overnight since")
		move("Check in", [asset])
		self.assertEqual((state(ASSET, asset)["out_overnight"], state(ASSET, asset)["out_since"]), (0, None))

	def test_lost_and_found(self):
		asset = self.issued()
		move("Report lost", [asset], police_reference="KMP/123")
		s = state(ASSET, asset)
		self.assertEqual((s["status"], s["holder"]), ("Lost or stolen", HOLDER))  # who lost it is kept
		self.assertRefused(move, "Found", [asset], contains="location")
		move("Found", [asset], to_location=self.store)
		s = state(ASSET, asset)
		self.assertEqual((s["status"], s["holder_type"], s["holder"], s["location"]),
			("Needs check", "Store", None, self.store))

	def test_check_and_repair_cycle(self):
		asset = make_asset().name
		move("Fault found", [{"item": asset, "condition": "Damaged"}])
		self.assertRefused(move, "Send to repair", [asset], contains="Repairer")
		self.assertRefused(move, "Send to repair", [asset], repairer="_Test Inv Repairer", contains="Fault")
		move("Send to repair", [asset], repairer="_Test Inv Repairer", fault="No signal",
			expected_return_date="2026-12-20")
		self.assertEqual((state(ASSET, asset)["status"], state(ASSET, asset)["location"]), ("In repair", None))
		self.assertRefused(move, "Back from repair", [asset], contains="location")
		move("Back from repair", [{"item": asset, "condition": "Good"}], to_location=self.store)
		self.assertEqual(state(ASSET, asset)["status"], "In store")
		move("Fault found", [asset])
		move("Pass check", [asset])
		self.assertEqual(state(ASSET, asset)["status"], "In store")

	def test_repair_refused_with_sims_inside(self):
		phone = make_asset(sim_slots=2).name
		line = make_line("0772000101").name
		move("Insert SIM", [{"item": line, "device": phone, "slot": "Slot 1"}])
		move("Fault found", [phone])
		self.assertRefused(move, "Send to repair", [phone], repairer="_Test Inv Repairer", fault="x",
			contains="Remove the SIMs first")
		move("Remove SIM", [line])
		move("Send to repair", [phone], repairer="_Test Inv Repairer", fault="x")

	def test_retire_needs_approval_and_wipe(self):
		phone = make_asset(category=phones()).name
		move("Fault found", [phone])
		doc = move("Retire", [phone], submit=False)
		self.assertRefused(doc.submit, contains="approve")
		approve_as(doc.name)
		doc.reload()
		self.assertRefused(doc.submit, contains="Data wiped")
		doc.reload()
		doc.data_wiped = 1
		doc.save()
		doc.submit()
		self.assertEqual(state(ASSET, phone)["status"], "Retired")

		laptop = make_asset(category=laptops()).name
		move("Fault found", [laptop])
		doc = move("Retire", [laptop], submit=False)
		approve_as(doc.name)
		doc.reload()
		self.assertRefused(doc.submit, contains="Data wiped")

	def test_retire_without_wipe_when_lost_or_not_a_phone(self):
		lost = make_asset(category=phones()).name
		move("Report lost", [lost])
		router = make_asset(category=category("Networking", "Asset", "RT")).name
		move("Fault found", [router])
		doc = move("Retire", [lost, router], submit=False)
		approve_as(doc.name)
		doc.reload()
		doc.submit()
		self.assertEqual({state(ASSET, lost)["status"], state(ASSET, router)["status"]}, {"Retired"})

	def test_data_wipe_follows_the_category(self):
		wiped = category("_Test Inv Wiped", "Asset", "WW")
		frappe.db.set_value("Inventory Category", wiped, "requires_data_wipe", 1)
		plain = category("_Test Inv Plain", "Asset", "PP")
		a, b = make_asset(category=wiped).name, make_asset(category=plain).name
		move("Fault found", [a, b])
		doc = move("Retire", [a, b], submit=False)
		approve_as(doc.name)
		doc.reload()
		err = self.assertRefused(doc.submit, contains="Data wiped")
		self.assertIn(a, str(err))
		doc.reload()
		doc.set("items", [r for r in doc.items if r.item == b])
		doc.save()
		approve_as(doc.name)  # the items changed, so it needs approving again
		doc.reload()
		doc.submit()
		self.assertEqual(state(ASSET, b)["status"], "Retired")

	def test_phones_and_laptops_marked_for_wipe(self):
		from vertex_inventory.install import mark_data_wipe

		for name in ("Phones", "Laptops"):
			if frappe.db.exists("Inventory Category", name):
				frappe.db.set_value("Inventory Category", name, "requires_data_wipe", 0)
		mark_data_wipe()
		for name in ("Phones", "Laptops"):
			if frappe.db.exists("Inventory Category", name):
				self.assertEqual(frappe.db.get_value("Inventory Category", name, "requires_data_wipe"), 1)
		self.assertEqual(frappe.db.get_value("Inventory Category", "Printers", "requires_data_wipe"), 0)

	def test_drafts_change_nothing(self):
		asset = make_asset().name
		before = state(ASSET, asset)
		move("Issue", [asset], submit=False, to_holder_type="Person", to_user=HOLDER)
		self.assertEqual(state(ASSET, asset), before)

	def test_whole_kit_in_one_movement(self):
		assets = [make_asset().name for _ in range(3)]
		doc = move("Issue", assets, to_holder_type="Person", to_user=HOLDER)
		self.assertEqual(len(doc.items), 3)
		self.assertEqual({state(ASSET, a)["holder"] for a in assets}, {HOLDER})

	def test_wrong_item_type_and_duplicates_refused(self):
		asset = make_asset().name
		self.assertRefused(move, "Issue", [{"item_type": LINE, "item": make_line("0772000102").name}],
			to_holder_type="Person", to_user=HOLDER, contains="moves Inventory Asset items only")
		self.assertRefused(move, "Issue", [asset, asset], to_holder_type="Person", to_user=HOLDER,
			contains="already in this movement")


class TestRulesTable(InventoryTestCase):
	def test_doctype_lists_exactly_the_rules(self):
		options = frappe.get_meta("Inventory Movement").get_field("movement_type").options.split("\n")
		self.assertEqual([o for o in options if o], list(RULES))


class TestLineTransitions(MovementCase):
	def test_issue_return_transfer_line(self):
		team = make_team("_Test Inv Team L", lead=HOLDER)
		line = make_line("0772000111").name
		self.assertRefused(move, "Return line", [line], contains="in the store")
		self.assertRefused(move, "Transfer line", [line], to_holder_type="Person", to_user=OTHER,
			contains="in the store")
		move("Issue line", [line], to_holder_type="Person", to_user=HOLDER)
		s = state(LINE, line)
		self.assertEqual((s["holder_type"], s["holder"], s["team"], s["status"]), ("Person", HOLDER, team, "Off"))
		self.assertRefused(move, "Issue line", [line], to_holder_type="Person", to_user=OTHER,
			contains="return or transfer")
		move("Transfer line", [line], to_holder_type="Person", to_user=OTHER)
		self.assertEqual(state(LINE, line)["holder"], OTHER)
		phone = make_asset(sim_slots=1).name
		move("Insert SIM", [{"item": line, "device": phone, "slot": "Slot 1"}])
		self.assertRefused(move, "Return line", [line], contains="remove the SIM first")
		move("Remove SIM", [line])
		move("Return line", [line])
		s = state(LINE, line)
		self.assertEqual((s["holder_type"], s["holder"], s["team"]), ("Store", None, None))

	def test_sim_slot_rules(self):
		phone = make_asset(sim_slots=1).name
		esim_phone = make_asset(sim_slots=1, has_esim=1).name
		a, c = (make_line(f"077200012{i}").name for i in (0, 2))
		b = make_line("0772000121", sim_type="eSIM").name
		self.assertRefused(move, "Insert SIM", [a], contains="choose the device")
		self.assertRefused(move, "Insert SIM", [{"item": a, "device": phone, "slot": "Slot 2"}], contains="has no Slot 2")
		self.assertRefused(move, "Insert SIM", [{"item": b, "device": phone, "slot": "eSIM"}], contains="has no eSIM")
		self.assertRefused(move, "Insert SIM", [{"item": a, "device": esim_phone, "slot": "eSIM"}],
			contains="is a physical SIM")
		self.assertRefused(move, "Insert SIM", [{"item": b, "device": esim_phone, "slot": "Slot 1"}],
			contains="is an eSIM")
		move("Insert SIM", [{"item": a, "device": phone, "slot": "Slot 1"}])
		s = state(LINE, a)
		self.assertEqual((s["location_kind"], s["in_device"], s["in_slot"]), ("In phone", phone, "Slot 1"))
		self.assertRefused(move, "Insert SIM", [{"item": c, "device": phone, "slot": "Slot 1"}],
			contains="already holds")
		self.assertRefused(move, "Insert SIM", [{"item": a, "device": esim_phone, "slot": "Slot 1"}],
			contains="remove the SIM first")
		move("Insert SIM", [{"item": b, "device": esim_phone, "slot": "eSIM"}])
		for status in ("Lost or stolen", "Retired", "In repair"):
			with self.subTest(device=status):
				dead = make_asset(sim_slots=2).name
				force(ASSET, dead, status=status)
				self.assertRefused(move, "Insert SIM", [{"item": c, "device": dead, "slot": "Slot 1"}],
					contains=f"is {status}; a SIM cannot go into it")
		force(LINE, c, status="Lost")
		self.assertRefused(move, "Insert SIM", [{"item": c, "device": esim_phone, "slot": "Slot 1"}],
			contains="is Lost")
		self.assertRefused(move, "Remove SIM", [c], contains="not in a phone")
		move("Remove SIM", [a])
		self.assertEqual(state(LINE, a)["location_kind"], "Loose")

	def test_status_moves(self):
		line = make_line("0772000131").name
		self.assertRefused(move, "Mark blocked", [line], contains="Reason")
		move("Mark blocked", [line], reason="Spam reports")
		s = state(LINE, line)
		self.assertEqual((s["status"], s["blocked_on"], s["blocked_reason"]),
			("Blocked", frappe.utils.today(), "Spam reports"))
		move("Mark active", [line])
		s = state(LINE, line)
		self.assertEqual((s["status"], s["last_checked_working"], s["blocked_on"], s["blocked_reason"]),
			("Active", frappe.utils.today(), None, None))
		move("Mark off", [line])
		self.assertEqual(state(LINE, line)["status"], "Off")
		move("Report line lost", [line], police_reference="KMP/9")
		self.assertEqual(state(LINE, line)["status"], "Lost")
		for movement_type in ("Mark active", "Mark off", "Report line lost", "Issue line", "Insert SIM"):
			with self.subTest(movement=movement_type):
				self.assertRefused(move, movement_type, [line], reason="x", to_holder_type="Person", to_user=OTHER,
					contains="is Lost")

	def test_retire_line(self):
		line = make_line("0772000141").name
		phone = make_asset(sim_slots=1).name
		move("Insert SIM", [{"item": line, "device": phone, "slot": "Slot 1"}])
		doc = move("Retire line", [line], submit=False)
		self.assertRefused(doc.submit, contains="approve")
		approve_as(doc.name)
		doc.reload()
		self.assertRefused(doc.submit, contains="remove the SIM first")
		move("Remove SIM", [line])
		doc.reload()
		doc.submit()
		self.assertEqual(state(LINE, line)["status"], "Retired")
		doc = move("Retire line", [line], submit=False)
		approve_as(doc.name)
		doc.reload()
		self.assertRefused(doc.submit, contains="is Retired")

	def test_lost_phone_takes_its_sims(self):
		phone = self.issued(sim_slots=2, has_esim=1)
		a, c = (make_line(f"077200015{i}").name for i in (0, 2))
		b = make_line("0772000151", sim_type="eSIM").name
		move("Insert SIM", [{"item": a, "device": phone, "slot": "Slot 1"},
			{"item": b, "device": phone, "slot": "eSIM"}])
		doc = move("Report lost", [phone])
		self.assertEqual([(r.item, r.auto_added) for r in doc.items], [(phone, 0), (a, 1), (b, 1)])
		self.assertEqual({state(LINE, a)["status"], state(LINE, b)["status"]}, {"Lost"})
		self.assertEqual(state(LINE, c)["status"], "Off")
		doc.cancel()
		self.assertEqual({state(LINE, a)["status"], state(LINE, b)["status"]}, {"Off"})
		self.assertEqual(state(ASSET, phone)["status"], "Issued")


class TestBulk(MovementCase):
	def test_stock_flow(self):
		item, other = bulk_item(), location("_Test Inv Other")
		move("Add stock", [{"item": item, "qty": 10}], to_location=self.store)
		self.assertEqual(stock(item, self.store), 10)
		self.assertRefused(move, "Issue stock", [{"item": item, "qty": 4, "from_location": self.store}],
			contains="person")
		move("Issue stock", [{"item": item, "qty": 4, "from_location": self.store}], to_holder_type="Person",
			to_user=HOLDER)
		self.assertEqual(stock(item, self.store), 6)
		move("Return stock", [{"item": item, "qty": 3, "to_location": other}], to_user=HOLDER)
		self.assertEqual(stock(item, other), 3)
		self.assertRefused(move, "Return stock", [{"item": item, "qty": 2, "to_location": other}], to_user=HOLDER,
			contains="holds only 1")
		move("Move stock", [{"item": item, "qty": 3, "from_location": other, "to_location": self.store}])
		self.assertEqual((stock(item, self.store), stock(item, other)), (9, 0))
		self.assertRefused(move, "Move stock", [{"item": item, "qty": 1, "from_location": other,
			"to_location": other}], contains="the same")
		doc = move("Write off stock", [{"item": item, "qty": 2, "from_location": self.store}], submit=False)
		self.assertRefused(doc.submit, contains="approve")
		approve_as(doc.name)
		doc.reload()
		doc.submit()
		self.assertEqual(stock(item, self.store), 7)

	def test_negative_stock_refused(self):
		item = bulk_item()
		move("Add stock", [{"item": item, "qty": 2}], to_location=self.store)
		for movement_type in ("Issue stock", "Move stock"):
			with self.subTest(movement=movement_type):
				self.assertRefused(move, movement_type, [{"item": item, "qty": 3, "from_location": self.store,
					"to_location": location("_Test Inv Other")}], to_user=HOLDER, contains="below zero")
		self.assertRefused(move, "Add stock", [{"item": item, "qty": 0}], to_location=self.store,
			contains="more than 0")
		self.assertEqual(stock(item, self.store), 2)


class TestCancel(MovementCase):
	def test_cancel_restores_exactly(self):
		team = make_team("_Test Inv Team C", lead=HOLDER)
		asset = make_asset().name
		before = state(ASSET, asset)
		doc = move("Issue", [{"item": asset, "condition": "Good"}], to_holder_type="Person", to_user=HOLDER)
		row = doc.items[0]
		self.assertEqual(set(json.loads(row.before_state)), set(STATE_FIELDS[ASSET]))
		self.assertEqual(json.loads(row.after_state)["team"], team)
		doc.cancel()
		self.assertEqual(state(ASSET, asset), before)

	def test_cancel_refused_after_a_later_movement(self):
		asset = make_asset().name
		issue = move("Issue", [asset], to_holder_type="Person", to_user=HOLDER)
		take = move("Take out", [asset])
		self.assertRefused(issue.cancel, contains="A later movement changed this item. Cancel that one first.")
		take.reload()
		take.cancel()
		issue.reload()
		issue.cancel()
		self.assertEqual(state(ASSET, asset)["status"], "In store")

	def test_bulk_cancel(self):
		item = bulk_item()
		add = move("Add stock", [{"item": item, "qty": 5}], to_location=self.store)
		issue = move("Issue stock", [{"item": item, "qty": 2, "from_location": self.store}], to_user=HOLDER)
		self.assertRefused(add.cancel, contains="A later movement changed this item")
		issue.reload()
		issue.cancel()
		add.reload()
		add.cancel()
		self.assertEqual(stock(item, self.store), 0)

	def test_line_cancel(self):
		line = make_line("0772000161").name
		before = state(LINE, line)
		doc = move("Mark blocked", [line], reason="Spam")
		doc.cancel()
		self.assertEqual(state(LINE, line), before)
