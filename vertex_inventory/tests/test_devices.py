# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Devices, the Overview in plain words, the dashboard API and the handover slip."""

import frappe

from vertex_inventory import api, devices, handover, insights
from vertex_inventory.movement_rules import ASSET, LINE
from vertex_inventory.tests.test_checks import team
from vertex_inventory.tests.test_movement_flow import as_user
from vertex_inventory.tests.test_movements import HOLDER, OTHER, MovementCase
from vertex_inventory.tests.utils import (
	APPROVER_USER, CLERK_USER, MANAGER_USER, force, frozen, laptops, make_asset, make_line, make_user, move, phones,
	state,
)

BYOD = "Personal (BYOD)"
LEAD = "inv.dev.lead@example.com"
OWNER = "inv.dev.owner@example.com"
TEAM_D = "_Test Inv Devices Team"


class DevicesCase(MovementCase):
	def setUp(self):
		super().setUp()
		make_user(CLERK_USER, "Inventory Clerk")
		make_user(MANAGER_USER, "Inventory Manager")
		make_user(APPROVER_USER, "Inventory Approver")
		make_user(LEAD, "Inventory Team Lead")
		make_user(OWNER)
		team(TEAM_D, lead=LEAD, partner=HOLDER)  # HOLDER works in the team; OTHER has no team

	def phone(self, holder=HOLDER, label="Phone B", **kw):
		name = make_asset(category=phones(), label=label, has_esim=1, **kw).name
		if holder:
			move("Issue", [name], to_holder_type="Person", to_user=holder)
		return name

	def personal(self, owner=OWNER, name="Dorothy Owner"):
		return make_asset(category=phones(), ownership=BYOD, byod_owner_name=name, byod_owner_user=owner,
			has_esim=1).name

	def add(self, number, phone, home=None, **kw):
		return as_user(CLERK_USER, devices.add_number, number, phone=phone, home=home, app=kw.pop("app", "WhatsApp"), **kw)


class TestSearch(DevicesCase):
	def test_every_number_format_finds_the_line(self):
		phone = self.phone()
		self.add("+447404991304", phone, home=self.personal())
		for typed in ("+44 7404 991304", "447404991304", "07404991304", "991304"):
			with self.subTest(typed=typed):
				hits = as_user(CLERK_USER, devices.search, typed)["numbers"]
				self.assertEqual([h["number"] for h in hits], ["+447404991304"])
		sentence = as_user(CLERK_USER, devices.search, "07404991304")["numbers"][0]["sentence"]
		self.assertIn("+44 7404 991304 is used by", sentence)
		self.assertIn("'s Phone B", sentence)
		self.assertIn("eSIM lives on Dorothy's phone", sentence)
		self.assertIn("Active", sentence)

	def test_people_and_phones_by_name(self):
		self.phone(label="Phone Q")
		hits = as_user(CLERK_USER, devices.search, "Phone Q")
		self.assertEqual([p["user"] for p in hits["phones"]], [HOLDER])

	def test_staff_only_see_their_own_numbers(self):
		phone = self.phone()
		self.add("+447404991305", phone)
		mine = as_user(HOLDER, devices.search, "991305")["numbers"]
		self.assertEqual(len(mine), 1)
		self.assertEqual(as_user(OTHER, devices.search, "991305")["numbers"], [])


class TestAddNumber(DevicesCase):
	def test_one_step_creates_issues_installs_and_records_the_app(self):
		phone = self.phone()
		home = self.personal()
		r = self.add("07404 991306", phone, home=home)["line"]
		self.assertEqual(r["number"], "+447404991306")
		line = state(LINE, "+447404991306")
		self.assertEqual((line["status"], line["holder"], line["in_device"], line["in_slot"]),
			("Active", HOLDER, home, "eSIM"))
		acc = frappe.get_doc("Line Account", {"line": "+447404991306"})
		self.assertEqual((acc.app, acc.running_on, acc.activated_using_device, acc.activated_using_person),
			("WhatsApp", phone, home, "Dorothy Owner"))
		self.assertEqual(r["used_on"], phone)

	def test_duplicate_says_who_has_it(self):
		phone = self.phone()
		self.add("+447404991307", phone)
		self.assertRefused(self.add, "07404991307", phone, contains="already recorded")
		try:
			self.add("07404991307", phone)
		except frappe.DuplicateEntryError as e:
			self.assertIn("used by", str(e))
		frappe.clear_messages()

	def test_esim_on_a_personal_phone_and_all_or_nothing(self):
		home = self.personal()
		self.add("+447404991308", None, home=home, app=None)
		self.assertEqual(state(LINE, "+447404991308")["in_device"], home)
		# a failure half way keeps nothing: no line is left behind
		self.assertRefused(self.add, "+447404991309", "VTX-NOPE-0000", home=home, contains="")
		self.assertFalse(frappe.db.exists(LINE, "+447404991309"))

	def test_only_it_adds_numbers(self):
		self.assertRefused(as_user, HOLDER, devices.add_number, "+447404991310")


class TestStatus(DevicesCase):
	def test_popover_status_rules(self):
		phone = self.phone()
		self.add("+447404991311", phone)
		self.assertRefused(as_user, CLERK_USER, devices.set_status, "+447404991311", "Blocked", contains="why")
		r = as_user(CLERK_USER, devices.set_status, "+447404991311", "Blocked", "WhatsApp banned")
		self.assertEqual((r["line"]["status"], r["offer_replace"]), ("Blocked", True))
		as_user(CLERK_USER, devices.set_status, "+447404991311", "Active")
		self.assertEqual(state(LINE, "+447404991311")["status"], "Active")

	def test_holder_may_block_own_number_only(self):
		phone = self.phone()
		self.add("+447404991312", phone)
		r = as_user(HOLDER, devices.set_status, "+447404991312", "Blocked", "Network blocked")
		self.assertEqual((r["line"]["status"], r["offer_replace"]), ("Blocked", False))
		self.assertRefused(as_user, HOLDER, devices.set_status, "+447404991312", "Active")
		self.assertRefused(as_user, OTHER, devices.set_status, "+447404991312", "Blocked", "x")
		as_user(HOLDER, devices.mark_lost, "+447404991312", "Dropped it")
		self.assertEqual(state(LINE, "+447404991312")["status"], "Lost")


class TestReplace(DevicesCase):
	def test_replace_blocked_moves_person_phone_and_apps(self):
		phone = self.phone()
		home = self.personal()
		self.add("+447404991313", phone, home=home)
		as_user(CLERK_USER, devices.set_status, "+447404991313", "Blocked", "WhatsApp banned")
		spare = make_line("+447404991314", sim_type="eSIM").name
		move("Mark active", [spare])
		r = as_user(CLERK_USER, devices.replace_blocked, "+447404991313", spare=spare)
		new = state(LINE, spare)
		self.assertEqual((new["holder"], new["in_device"], new["status"]), (HOLDER, home, "Active"))
		self.assertEqual(r["line"]["used_on"], phone)
		self.assertEqual(frappe.db.get_value("Line Account", {"line": "+447404991313"}, "status"), "Banned")
		self.assertEqual(frappe.db.get_value("Line Account", {"line": spare}, ["status", "running_on"]), ("Running", phone))
		events = as_user(CLERK_USER, devices.history, LINE, spare)["events"]
		self.assertTrue(any("eplaced +44 7404 991313 with +44 7404 991314" in e["text"] and "WhatsApp banned" in e["text"]
			for e in events))

	def test_only_blocked_numbers_and_free_spares(self):
		phone = self.phone()
		self.add("+447404991315", phone)
		self.assertRefused(as_user, CLERK_USER, devices.replace_blocked, "+447404991315", number="+447404991316",
			contains="Only a blocked")
		as_user(CLERK_USER, devices.set_status, "+447404991315", "Blocked", "Lost")
		busy = make_line("+447404991317").name  # Off, not a spare
		self.assertRefused(as_user, CLERK_USER, devices.replace_blocked, "+447404991315", spare=busy, contains="not a free spare")
		r = as_user(CLERK_USER, devices.replace_blocked, "+447404991315", number="07404991318")
		self.assertEqual(r["line"]["number"], "+447404991318")
		self.assertEqual(state(LINE, "+447404991318")["holder"], HOLDER)


class TestMoveAndHome(DevicesCase):
	def test_move_to_another_phone_and_change_esim_home(self):
		a = self.phone()
		b = self.phone(holder=OTHER, label="Phone C")
		self.add("+447404991319", a)
		as_user(CLERK_USER, devices.move_number, "+447404991319", b)
		self.assertEqual(state(LINE, "+447404991319")["holder"], OTHER)
		self.assertEqual(frappe.db.get_value("Line Account", {"line": "+447404991319"}, "running_on"), b)
		home = self.personal()
		as_user(CLERK_USER, devices.change_home, "+447404991319", home)
		self.assertEqual(state(LINE, "+447404991319")["in_device"], home)
		as_user(CLERK_USER, devices.change_home, "+447404991319", devices.NOT_RECORDED)
		self.assertEqual(state(LINE, "+447404991319")["location_kind"], "Loose")


class TestLeaving(DevicesCase):
	def test_complete_refused_until_everything_is_done(self):
		home = self.personal(owner=OWNER)
		phone = self.phone(holder=OTHER, label="Phone E")
		self.add("+447404991320", phone, home=home)  # a company eSIM on OWNER's personal phone
		acc = frappe.get_doc({"doctype": "Line Account", "line": "+447404991320", "app": "Telegram", "status": "Running",
			"running_on": home, "activated_using_person": "Dorothy Owner"}).insert()
		s = as_user(CLERK_USER, devices.leaving, OWNER, 1)
		self.assertEqual((len(s["esims"]), len(s["accounts"]), s["done"], s["started"]), (1, 1, False, True))
		self.assertRefused(as_user, CLERK_USER, devices.complete_leaving, OWNER, contains="Not finished")
		as_user(CLERK_USER, devices.change_home, "+447404991320", phone)
		as_user(CLERK_USER, devices.sign_out, acc.name)
		s = as_user(CLERK_USER, devices.complete_leaving, OWNER)
		self.assertTrue(s["done"])
		self.assertFalse(frappe.db.exists("ToDo", {"reference_name": OWNER, "status": "Open"}))
		self.assertRefused(as_user, CLERK_USER, devices.disable_user, OWNER)  # a clerk cannot disable
		as_user(MANAGER_USER, devices.disable_user, OWNER)
		self.assertEqual(frappe.db.get_value("User", OWNER, "enabled"), 0)

	def test_devices_they_hold_block_complete(self):
		self.phone(holder=OWNER, label="Phone F")
		self.assertRefused(as_user, CLERK_USER, devices.complete_leaving, OWNER, contains="1 device")


class TestPeopleAndScope(DevicesCase):
	def test_person_view_and_who_sees_what(self):
		phone = self.phone()
		self.add("+447404991321", phone, home=self.personal())
		loose = make_line("+447404991322").name
		move("Issue line", [loose], to_holder_type="Person", to_user=HOLDER)
		v = as_user(CLERK_USER, devices.person, HOLDER)
		self.assertEqual([p["title"] for p in v["phones"]], ["Phone B"])
		self.assertEqual([r["number"] for r in v["phones"][0]["numbers"]], ["+447404991321"])
		self.assertEqual([r["number"] for r in v["loose"]], [loose])
		self.assertTrue(as_user(HOLDER, devices.person, HOLDER))  # own card
		self.assertRefused(as_user, OTHER, devices.person, HOLDER)
		self.assertTrue(as_user(LEAD, devices.person, HOLDER))  # their team
		self.assertRefused(as_user, LEAD, devices.person, OTHER)
		self.assertFalse(as_user(APPROVER_USER, devices.person, HOLDER)["can_act"])
		self.assertRefused(as_user, APPROVER_USER, devices.add_number, "+447404991323")
		card = next(c for c in as_user(CLERK_USER, devices.home)["people"] if c["user"] == HOLDER)
		self.assertEqual((card["phones"], card["numbers"]), (1, 2))
		self.assertEqual(card["homes"][0]["name"], "Dorothy's phone")
		self.assertEqual(card["homes"][0]["colour"], devices.colour("Dorothy Owner"))

	def test_esim_homes_flag_personal_phones(self):
		phone = self.phone()
		home = self.personal()
		self.add("+447404991324", phone, home=home)
		h = next(x for x in as_user(CLERK_USER, devices.esim_homes)["homes"] if x["asset"] == home)
		self.assertIn("move before this person leaves", h["warning"])
		self.assertEqual(h["groups"][0]["numbers"][0]["number"], "+447404991324")


class TestOverview(DevicesCase):
	def test_tiles_equal_record_counts_and_byod_has_its_own_tile(self):
		p = devices.Picture()
		before = {t["category"]: t for t in insights.tiles(p, insights.missing_list(p))["categories"]}
		cat = phones()
		self.phone()
		make_asset(category=cat)  # in the store
		lost = self.phone(label="Phone L")
		move("Report lost", [lost], reason="Gone")
		home = self.personal()
		self.add("+447404991325", None, home=home, app=None)
		p = devices.Picture()
		t = insights.tiles(p, insights.missing_list(p))
		row = next(x for x in t["categories"] if x["category"] == cat)
		old = before.get(cat, {"total": 0, "with_people": 0, "store": 0, "missing": 0})
		self.assertEqual(row["total"] - old["total"], 3)  # the personal phone is not counted
		self.assertEqual((row["with_people"] - old["with_people"], row["store"] - old["store"],
			row["missing"] - old["missing"]), (1, 1, 1))
		self.assertEqual(row["total"], row["with_people"] + row["store"] + row["missing"])
		self.assertGreaterEqual(t["personal_phones_with_esims"], 1)
		total_assets = frappe.db.count(ASSET, {"category": cat, "status": ["!=", "Retired"], "ownership": ["!=", BYOD]})
		self.assertEqual(row["total"], total_assets)

	def test_no_team_and_office_store_groups(self):
		self.phone(holder=HOLDER, label="Phone T")
		self.phone(holder=OTHER, label="Phone N")
		make_asset(category=laptops(), label="Spare laptop")
		groups = {g["key"]: g for g in insights.gadgets_by_team(devices.Picture())}
		self.assertIn("Phone T", [i["title"] for r in groups[TEAM_D]["rows"] for i in r["items"]])
		self.assertIn("Phone N", [i["title"] for r in groups[insights.NO_TEAM]["rows"] for i in r["items"]])
		self.assertIn("Spare laptop", [i["title"] for r in groups[insights.STORE]["rows"] for i in r["items"]])
		order = [g["key"] for g in insights.gadgets_by_team(devices.Picture())]
		self.assertLess(order.index(insights.NO_TEAM), order.index(insights.STORE))

	def test_missing_list_covers_every_source(self):
		from vertex_inventory.vertex_inventory.doctype.weekly_check.weekly_check import create

		lost = self.phone(label="Phone 1")
		move("Report lost", [lost], reason="Gone")
		unverified = self.phone(label="Phone 2")
		missed = self.phone(holder=OTHER, label="Phone 3")
		out = self.phone(label="Phone 4")
		with frozen("2026-12-08 18:00:00"):
			move("Take out", [out])
		force(ASSET, out, out_overdue=1)
		week = frappe.utils.getdate("2026-12-07")
		c = create(HOLDER, week, [(ASSET, unverified)])
		frappe.db.set_value("Weekly Check Row", {"parent": c.name}, "answer", "Not with me")
		c2 = create(OTHER, week, [(ASSET, missed)])
		frappe.db.set_value("Weekly Check", c2.name, "status", "Missed")
		repair = make_asset(category=phones(), label="Phone 5").name
		move("Fault found", [repair], condition="Damaged")
		job = frappe.get_doc({"doctype": "Repair Job", "asset": repair, "repairer": "_Test Inv Repairer", "fault": "Screen",
			"expected_return": "2026-11-01"}).insert()
		from vertex_inventory.vertex_inventory.doctype.repair_job.repair_job import send

		send(job.name)
		kinds = {m["item"]: (m["kind"], m["text"]) for m in insights.missing_list()}
		self.assertEqual(kinds[lost][0], "lost")
		self.assertIn("Phone 1 reported lost", kinds[lost][1])
		self.assertEqual(kinds[unverified][0], "unverified")
		self.assertIn("not confirmed in Friday's check", kinds[unverified][1])
		self.assertEqual(kinds[missed][0], "missed")
		self.assertEqual(kinds[out][0], "takeout")
		self.assertIn("not checked in", kinds[out][1])
		self.assertEqual(kinds[repair][0], "repair")
		groups = insights.missing_by_person(insights.missing_list())
		self.assertEqual(groups[-1]["name"], "Office / store")  # the repair has no person

	def test_overview_page_roles(self):
		self.assertTrue(as_user(APPROVER_USER, insights.overview_page)["tiles"])
		self.assertFalse(as_user(APPROVER_USER, insights.overview_page)["can_act"])
		self.assertRefused(as_user, LEAD, insights.overview_page)


class TestDashboardSummary(DevicesCase):
	def test_per_role_and_cache(self):
		self.phone()
		other = self.phone(holder=OTHER, label="Phone Z")
		move("Report lost", [other], reason="Gone")
		frappe.cache.delete_value(api.GENERATION)
		full = as_user(MANAGER_USER, api.dashboard_summary)
		self.assertIn(other, [m["item"] for m in full["missing"]])
		self.assertTrue(as_user(APPROVER_USER, api.dashboard_summary)["gadgets"])
		mine = as_user(LEAD, api.dashboard_summary)
		self.assertEqual(mine["team"], TEAM_D)
		self.assertNotIn(other, [m["item"] for m in mine["missing"]])  # OTHER is not in the team
		self.assertRefused(as_user, HOLDER, api.dashboard_summary)
		# cached until a movement happens
		lost2 = self.phone(label="Phone Y")
		frappe.cache.set_value(api.GENERATION, "fixed")
		first = as_user(MANAGER_USER, api.dashboard_summary)
		frappe.db.set_value(ASSET, lost2, "label", "Phone Y2")  # not a movement: still cached
		self.assertEqual(as_user(MANAGER_USER, api.dashboard_summary), first)
		move("Report lost", [lost2], reason="Gone")
		self.assertIn(lost2, [m["item"] for m in as_user(MANAGER_USER, api.dashboard_summary)["missing"]])


class TestHandover(DevicesCase):
	def test_slip_renders(self):
		phone = self.phone()
		self.add("+447404991326", phone)
		mov = frappe.get_all("Inventory Movement", filters={"movement_type": "Issue", "to_user": HOLDER, "docstatus": 1},
			pluck="name", order_by="creation desc", limit=1)[0]
		html = handover.slip_html(HOLDER, mov)
		self.assertIn("Phone B", html)
		self.assertIn("+44 7404 991326", html)
		self.assertIn("data:image/png;base64", html)
		frappe.local.response = frappe._dict()
		as_user(CLERK_USER, handover.handover_slip, movement=mov)
		self.assertTrue(frappe.local.response.filecontent.startswith(b"%PDF"))
		frappe.local.response = frappe._dict()
		as_user(HOLDER, lambda: handover.handover_slip(user=HOLDER))  # their own
		self.assertRefused(as_user, OTHER, lambda: handover.handover_slip(user=HOLDER))
