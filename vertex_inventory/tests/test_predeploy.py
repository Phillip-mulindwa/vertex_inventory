# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Pre-deploy fixes from the browser test: personal (BYOD) phones, lost-item checklists, returns
with SIMs inside, UK numbers and mobile networks, asset labels, eSIMs and the count-day format."""

import frappe

from vertex_inventory import screens
from vertex_inventory.movement_rules import ASSET, LINE
from vertex_inventory.tests.test_movement_flow import as_user
from vertex_inventory.tests.test_movements import HOLDER, OTHER, MovementCase
from vertex_inventory.tests.utils import (
	CLERK_USER, MANAGER_USER, category, force, laptops, location, make_asset, make_line, make_user, move, phones,
	state,
)
from vertex_inventory.vertex_inventory.doctype.inventory_movement import inventory_movement as api

BYOD = "Personal (BYOD)"


def byod_phone(**kw):
	return make_asset(category=phones(), ownership=BYOD, byod_owner_name="Faven Test", has_esim=1, **kw).name


class TestByod(MovementCase):
	def test_every_asset_movement_is_refused(self):
		phone = byod_phone()
		for movement_type, header in (("Issue", {"to_holder_type": "Person", "to_user": HOLDER}),
				("Fault found", {}), ("Report lost", {})):
			self.assertRefused(move, movement_type, [phone], contains="not company stock", **header)
		self.assertEqual(state(ASSET, phone)["status"], "In store")

	def test_a_kit_never_picks_a_byod_phone(self):
		kit = frappe.get_doc({"doctype": "Kit Template", "kit_name": "_Test Inv BYOD Kit",
			"lines": [{"category": phones(), "qty": 2}]}).insert()
		mine = byod_phone()
		company = make_asset(category=phones()).name
		result = api.make_kit_issue(HOLDER, kit.name)
		items = [r.item for r in frappe.get_doc("Inventory Movement", result["movement"]).items]
		self.assertEqual(items, [company])
		self.assertNotIn(mine, items)
		self.assertIn("needed 2, found 1", result["shortfalls"][0]["message"])

	def test_not_free_stock_and_no_actions(self):
		make_user(CLERK_USER, "Inventory Clerk")
		phone = byod_phone()
		free = {r.category: r.qty for r in as_user(CLERK_USER, screens.desk_panels)["free"]}
		before = free.get(phones(), 0)
		make_asset(category=phones())
		free = {r.category: r.qty for r in as_user(CLERK_USER, screens.desk_panels)["free"]}
		self.assertEqual(free.get(phones(), 0), before + 1)
		self.assertEqual(as_user(CLERK_USER, screens.item_card, ASSET, phone)["actions"], [])

	def test_only_an_esim_goes_into_a_byod_phone(self):
		phone = byod_phone(sim_slots=2)
		line = make_line("0772900001").name
		self.assertRefused(move, "Insert SIM", [{"item": line, "device": phone, "slot": "Slot 1"}],
			contains="only an eSIM")


class TestLost(MovementCase):
	def setUp(self):
		super().setUp()
		make_user(MANAGER_USER, "Inventory Manager")
		make_user("inv.approver@example.com", "Inventory Approver")

	def test_one_checklist_and_alerts_and_accounts_untouched(self):
		phone = make_asset(category=phones(), mdm_enrolled=1, label="SCR-LOST").name
		move("Issue", [phone], to_holder_type="Person", to_user=HOLDER)
		line = make_line("0772900011").name
		move("Insert SIM", [{"item": line, "device": phone, "slot": "Slot 1"}])
		acc = frappe.get_doc({"doctype": "Line Account", "line": line, "app": "WhatsApp", "status": "Running",
			"running_on": phone, "activated_using_person": "Faven"}).insert()
		mov = move("Report lost", [phone], reason="Left in a taxi")
		todos = frappe.get_all("ToDo", filters={"reference_name": mov.name}, pluck="description")
		self.assertEqual(len(todos), 1)
		text = frappe.utils.strip_html(todos[0])
		for part in ("Lock and wipe SCR-LOST", f"Block the SIM {line}", f"Sign out or move WhatsApp on {line}",
				"write it off or charge"):
			self.assertIn(part, text)
		for user in (MANAGER_USER, "inv.approver@example.com"):
			self.assertTrue(frappe.db.exists("Notification Log", {"for_user": user, "document_name": mov.name}))
		self.assertEqual(frappe.db.get_value("Line Account", acc.name, "status"), "Running")

	def test_lost_line_alone(self):
		line = make_line("0772900012").name
		move("Issue line", [line], to_holder_type="Person", to_user=HOLDER)
		mov = move("Report line lost", [line])
		self.assertEqual(frappe.db.count("ToDo", {"reference_name": mov.name}), 1)


class TestReturnWithSims(MovementCase):
	def setUp(self):
		super().setUp()
		self.loc = location()
		self.phone = make_asset(category=phones()).name
		move("Issue", [self.phone], to_holder_type="Person", to_user=HOLDER)
		self.line = make_line("0772900021").name
		move("Issue line", [self.line], to_holder_type="Person", to_user=HOLDER)
		move("Insert SIM", [{"item": self.line, "device": self.phone, "slot": "Slot 1"}])

	def ret(self, choice=None):
		return move("Return", [{"item": self.phone, "condition": "Good"}], to_location=self.loc, sims_on_return=choice)

	def test_refused_without_a_choice(self):
		self.assertRefused(self.ret, contains="Choose whether the SIMs go to the store")
		self.assertEqual(state(ASSET, self.phone)["status"], "Issued")

	def test_sims_go_with_the_phone(self):
		mov = self.ret("Go to the store with the phone")
		line = state(LINE, self.line)
		self.assertEqual((line["holder_type"], line["in_device"]), ("Store", self.phone))
		self.assertEqual(len(mov.items), 2)
		mov.reload()
		frappe.set_user("Administrator")
		make_user(MANAGER_USER, "Inventory Manager")
		as_user(MANAGER_USER, mov.cancel)
		self.assertEqual(state(LINE, self.line)["holder"], HOLDER)

	def test_holder_keeps_the_removed_sims(self):
		self.ret("Remove SIMs, holder keeps them")
		line = state(LINE, self.line)
		self.assertEqual((line["holder"], line["location_kind"], line["in_device"]), (HOLDER, "Loose", None))

	def test_the_dialog_asks_only_when_sims_are_inside(self):
		make_user(CLERK_USER, "Inventory Clerk")
		card = as_user(CLERK_USER, screens.item_card, ASSET, self.phone)
		ret = next(a for a in card["actions"] if a["type"] == "Return")
		self.assertIn("sims_on_return", [f["fieldname"] for f in ret["fields"]])


class TestApprovalDetails(MovementCase):
	def test_waiting_and_ready_to_submit_show_the_details(self):
		from vertex_inventory.tests.utils import approve_as

		make_user(CLERK_USER, "Inventory Clerk")
		phone = make_asset(category=category("Networking", "Asset", "RT"), make="TP-Link", model="AX1500",
			label="RT-HQ").name
		move("Fault found", [phone])
		draft = as_user(CLERK_USER, move, "Retire", [phone], submit=False, reason="Burnt out")
		waiting = next(a for a in screens.waiting_approvals(CLERK_USER) if a["name"] == draft.name)
		self.assertEqual(waiting["items"][0]["label"], "RT-HQ")
		self.assertEqual(waiting["items"][0]["what"], "TP-Link AX1500")
		self.assertEqual(waiting["reason"], "Burnt out")
		approve_as(draft.name)
		ready = as_user(CLERK_USER, screens.desk_panels)["todos"]["approved"]
		self.assertIn(draft.name, [a["name"] for a in ready])
		as_user(CLERK_USER, screens.submit_draft, doctype="Inventory Movement", name=draft.name)
		self.assertEqual(state(ASSET, phone)["status"], "Retired")


class TestLineRegister(MovementCase):
	def test_registered_under_column_and_filter(self):
		from frappe.desk.query_report import run

		make_line("0772900031", registered_under="Vertex International")
		make_line("0772900032", registered_under="Jane Holder")
		result = run("Line Register", filters={"registered_under": "vertex intern"})
		names = [r["name"] for r in result["result"] if isinstance(r, dict)]
		self.assertIn("+256772900031", names)
		self.assertNotIn("+256772900032", names)
		self.assertIn("registered_under", [c["fieldname"] for c in result["columns"]])


class TestLineSummary(MovementCase):
	def test_a_number_answers_in_one_look(self):
		phone = byod_phone()
		line = make_line("0772900041", registered_under="Vertex International", sim_type="eSIM").name
		move("Issue line", [line], to_holder_type="Person", to_user=HOLDER)
		move("Insert SIM", [{"item": line, "device": phone, "slot": "eSIM"}])
		frappe.get_doc({"doctype": "Line Account", "line": line, "app": "WhatsApp", "status": "Running",
			"running_on": phone, "activated_using_person": "Faven", "activated_using_device": phone}).insert()
		s = screens.line_summary(line)
		self.assertEqual(s["registered_under"], "Vertex International")
		self.assertEqual(s["sim_type"], "eSIM")
		self.assertIn(phone, s["sim_where"])
		self.assertIn("Faven Test's own phone", s["sim_where"])
		self.assertEqual(s["activated_using"], [f"Faven · {phone}"])
		self.assertEqual(s["used_by"], frappe.utils.get_fullname(HOLDER))


class TestNumbers(MovementCase):
	def test_uk_and_e164(self):
		from vertex_inventory.validators import normalise_number as n

		self.assertEqual(n("447700900123"), "+447700900123")
		self.assertEqual(n("07700 900123"), "+447700900123")  # default country code +44
		self.assertEqual(n("07700900123", "EE"), "+447700900123")
		self.assertEqual(n("0772123456", "MTN"), "+256772123456")  # the network's country wins
		self.assertEqual(n("+33612345678"), "+33612345678")  # any E.164
		frappe.db.set_single_value("Inventory Settings", "default_country_code", "+256")
		self.assertEqual(n("0772123456"), "+256772123456")
		with self.assertRaises(frappe.ValidationError) as ctx:
			n("12")
		self.assertIn("+447700900123 (UK)", str(ctx.exception))
		self.assertIn("+256772123456 (Uganda)", str(ctx.exception))

	def test_a_typed_number_is_found_whatever_its_country(self):
		from vertex_inventory.vertex_inventory.doctype.stock_count.stock_count import find_item

		make_line("0772900051", network="MTN")
		make_line("07700900051", network="EE")
		self.assertEqual(find_item("0772900051"), (LINE, "+256772900051"))
		self.assertEqual(find_item("07700900051"), (LINE, "+447700900051"))

	def test_duplicate_number_is_a_clear_error(self):
		make_line("07700900052", network="EE")
		self.assertRefused(make_line, "+447700900052", network="EE", contains="already exists")

	def test_network_days_decide_at_risk(self):
		from vertex_inventory import schedulers
		from vertex_inventory.tests.utils import frozen

		frappe.db.set_value("Mobile Network", "giffgaff", "inactivity_warning_days", 10)
		with frozen("2026-12-01 09:00:00"):
			line = make_line("07700900053", network="giffgaff").name
			other = make_line("07700900054", network="EE").name
			move("Mark active", [line])
			move("Mark active", [other])
		with frozen("2026-12-20 09:00:00"):
			schedulers.lines_at_risk(frappe.utils.now_datetime())
		self.assertEqual(state(LINE, line)["status"], "At risk")
		self.assertEqual(state(LINE, other)["status"], "Active")  # 60 days from Settings

	def test_lost_uk_and_uganda_lines(self):
		from vertex_inventory import lost

		uk = frappe._dict(name="+447700900055", network="EE", sim_type="eSIM")
		ug = frappe._dict(name="+256772900055", network="MTN", sim_type="Physical SIM")
		self.assertIn("request a replacement SIM/eSIM", lost.block_step(uk))
		self.assertNotIn("police", lost.block_step(uk))
		self.assertIn("police letter", lost.block_step(ug))


class TestLabel(MovementCase):
	def test_label_is_unique_searchable_and_printed(self):
		from vertex_inventory import labels

		make_user(CLERK_USER, "Inventory Clerk")
		phone = make_asset(category=phones(), label="SCR-07").name
		self.assertRefused(make_asset, category=phones(), label="SCR-07", contains="already on")
		make_asset(category=phones(), label="")  # many blanks are fine
		self.assertEqual(as_user(CLERK_USER, screens.lookup, "SCR-07")["name"], phone)
		self.assertIn(phone, [h["name"] for h in as_user(CLERK_USER, screens.search, "SCR-0")])
		self.assertIn("SCR-07", labels.sheet_html([phone]))


class TestEsims(MovementCase):
	def test_many_esims_in_one_phone_and_on_the_card(self):
		make_user(CLERK_USER, "Inventory Clerk")
		phone = byod_phone()
		esims = [make_line(f"0770090006{i}", network="EE", sim_type="eSIM").name for i in range(3)]
		move("Insert SIM", [{"item": n, "device": phone, "slot": "eSIM"} for n in esims])
		card = as_user(CLERK_USER, screens.item_card, ASSET, phone)
		self.assertEqual(sorted(s["name"] for s in card["esims"]), sorted(esims))
		line_card = as_user(CLERK_USER, screens.item_card, LINE, esims[0])
		self.assertEqual([a["label"] for a in line_card["actions"] if a["type"] == "Remove SIM"], ["Remove eSIM"])
		move("Remove SIM", [esims[0]])
		self.assertEqual(state(LINE, esims[0])["location_kind"], "Loose")

	def test_esim_report_flags_personal_phones(self):
		from frappe.desk.query_report import run

		phone = byod_phone()
		line = make_line("07700900071", network="EE", sim_type="eSIM").name
		move("Insert SIM", [{"item": line, "device": phone, "slot": "eSIM"}])
		rows = [r for r in run("eSIMs by Device", filters={})["result"] if isinstance(r, dict) and r.get("line") == line]
		self.assertEqual(rows[0]["device"], phone)
		self.assertEqual(rows[0]["personal"], 1)

	def test_cannot_disable_an_owner_whose_phone_holds_company_esims(self):
		owner = make_user("inv.faven@example.com")
		phone = make_asset(category=phones(), ownership=BYOD, byod_owner_name="Faven", byod_owner_user=owner,
			has_esim=1).name
		line = make_line("07700900072", network="EE", sim_type="eSIM").name
		move("Insert SIM", [{"item": line, "device": phone, "slot": "eSIM"}])
		user = frappe.get_doc("User", owner)
		user.enabled = 0
		self.assertRefused(user.save, contains="Company eSIMs are still installed")


class TestMercyView(MovementCase):
	def test_missing_list_and_people_table(self):
		make_user(MANAGER_USER, "Inventory Manager")
		make_user(HOLDER)
		lost = make_asset(category=phones(), label="LOST-01").name
		kept = make_asset(category=phones()).name
		laptop = make_asset(category=laptops()).name
		move("Issue", [lost, kept, laptop], to_holder_type="Person", to_user=HOLDER)
		line = make_line("07700900081", network="EE").name
		move("Issue line", [line], to_holder_type="Person", to_user=HOLDER)
		move("Mark blocked", [line], reason="Banned")
		move("Report lost", [lost])
		d = as_user(MANAGER_USER, screens.overview)
		self.assertIn((ASSET, lost), [(m["item_type"], m["name"]) for m in d["missing"]])
		row = next(p for p in d["people"] if p["user"] == HOLDER)
		self.assertEqual((row["phones"], row["laptops"], row["lines"], row["blocked"], row["lost"]), (1, 1, 1, 1, 1))
		self.assertEqual(row["missing"], [lost])
		items = as_user(MANAGER_USER, screens.person_items, HOLDER)["items"]
		self.assertEqual({i["name"] for i in items}, {lost, kept, laptop, line})
		self.assertRefused(as_user, HOLDER, screens.person_items, HOLDER)


class TestKampalaSchedule(MovementCase):
	def test_jobs_fire_at_kampala_time_on_a_utc_site(self):
		from vertex_inventory import weekly
		from vertex_inventory.tests.utils import frozen

		zone = frappe.db.get_single_value("System Settings", "time_zone")
		frappe.db.set_single_value("System Settings", "time_zone", "UTC")
		frappe.cache.delete_value("time_zone")
		try:
			frappe.db.set_single_value("Inventory Settings", "weekly_check_day", "Friday")
			# 12:00 UTC on Friday is 15:00 in Kampala
			with frozen("2026-12-11 12:00:00+00:00"):
				self.assertEqual(weekly.now().strftime("%a %H:%M"), "Fri 15:00")
				self.assertEqual(weekly.to_system(weekly.now()).strftime("%H:%M"), "12:00")
			from vertex_inventory.vertex_inventory.doctype.inventory_settings.inventory_settings import schedule_note

			self.assertIn("Kampala", schedule_note())
		finally:
			frappe.db.set_single_value("System Settings", "time_zone", zone)
			frappe.cache.delete_value("time_zone")
