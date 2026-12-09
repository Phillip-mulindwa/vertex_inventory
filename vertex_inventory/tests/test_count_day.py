# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Count-day import: dry run lists every error and keeps nothing; import is all or nothing."""

import frappe

from vertex_inventory import count_day
from vertex_inventory.movement_rules import ASSET, LINE
from vertex_inventory.tests.test_finance import as_user
from vertex_inventory.tests.test_movements import HOLDER, OTHER, MovementCase
from vertex_inventory.tests.utils import (
	CLERK_USER, MANAGER_USER, bulk_item, category, imei, location, make_user, phones, state, stock,
)

ASSET_HEAD = "category,make,model,imei_1,ownership,byod_owner_name,location,holder\n"


def upload(content: str, name="count.csv", user=MANAGER_USER) -> str:
	"""The manager uploads the file, as on the Count Day page."""
	return as_user(user, lambda: frappe.get_doc({"doctype": "File", "file_name": name, "content": content,
		"is_private": 1}).insert().file_url)


class CountDayCase(MovementCase):
	def setUp(self):
		super().setUp()
		make_user(MANAGER_USER, "Inventory Manager")
		make_user(CLERK_USER, "Inventory Clerk")
		make_user(HOLDER)
		make_user(OTHER)
		self.loc = location("_Test Inv Count Store")

	def assets_csv(self, *rows):
		return ASSET_HEAD + "".join(",".join(r) + "\n" for r in rows)

	def created(self, field, value):
		return frappe.db.exists(ASSET, {field: value})


class TestAssets(CountDayCase):
	def test_dry_run_keeps_nothing_and_import_keeps_everything(self):
		csv = self.assets_csv(
			[phones(), "Samsung", "A15", imei(701), "Company", "", self.loc, HOLDER],
			[phones(), "Tecno", "Spark", imei(702), "Company", "", self.loc, ""],
			["# example row", "", "", "", "", "", "", ""],
		)
		url = upload(csv)
		r = as_user(MANAGER_USER, count_day.dry_run, "assets", url)
		self.assertEqual((r["ok"], r["rows"], r["errors"]), (True, 2, []))
		self.assertFalse(self.created("imei_1", imei(701)))
		r = as_user(MANAGER_USER, count_day.import_file, "assets", url)
		self.assertTrue(r["kept"])
		held = state(ASSET, self.created("imei_1", imei(701)))
		self.assertEqual((held["status"], held["holder"], held["location"]), ("Issued", HOLDER, self.loc))
		stored = frappe.get_doc(ASSET, self.created("imei_1", imei(702)))
		self.assertEqual((stored.status, stored.location, stored.opening_stock), ("In store", self.loc, 1))

	def test_one_summary_per_holder_and_no_ack_reminders(self):
		csv = self.assets_csv(*[[phones(), "Samsung", "A15", imei(710 + i), "Company", "", self.loc, HOLDER]
			for i in range(3)])
		as_user(MANAGER_USER, count_day.import_file, "assets", upload(csv))
		notes = frappe.get_all("Notification Log", filters={"for_user": HOLDER}, pluck="subject")
		self.assertEqual(len(notes), 1)
		self.assertIn("3 items", notes[0])
		issues = frappe.get_all("Inventory Movement", filters={"movement_type": "Issue", "to_user": HOLDER,
			"docstatus": 1}, pluck="name")
		self.assertEqual(len(issues), 3)
		for name in issues:
			self.assertTrue(frappe.db.exists("Inventory Alert Log", {"key": f"ack:{name}"}))

	def test_every_error_per_row_and_never_partial(self):
		csv = self.assets_csv(
			[phones(), "Samsung", "A15", imei(720), "Company", "", self.loc, ""],  # fine
			["No Such Category", "X", "Y", imei(721), "Company", "", self.loc, ""],
			[phones(), "Samsung", "A15", imei(720), "Company", "", self.loc, ""],  # same IMEI as row 2
			[phones(), "Samsung", "A15", imei(722), "Company", "", self.loc, "nobody@example.com"],
			[phones(), "Samsung", "A15", imei(723), "Company", "", "Nowhere", ""],
		)
		url = upload(csv)
		r = as_user(MANAGER_USER, count_day.dry_run, "assets", url)
		self.assertFalse(r["ok"])
		# both rows with the same IMEI are named, with each other's line
		self.assertEqual([e["line"] for e in r["errors"]], [2, 3, 4, 5, 6])
		self.assertIn("appears twice in this file, lines 2 and 4", r["errors"][0]["error"])
		self.assertIn("No category No Such Category", r["errors"][1]["error"])
		self.assertIn("nobody@example.com", r["errors"][3]["error"])
		r = as_user(MANAGER_USER, count_day.import_file, "assets", url)
		self.assertFalse(r["kept"])
		self.assertFalse(self.created("imei_1", imei(720)))  # the good row was not kept either

	def test_wrong_columns_refused(self):
		self.assertRefused(count_day.parse, "assets", "category,colour\nPhones,red\n", contains="Unknown: colour")
		self.assertRefused(count_day.parse, "assets", "make,model\nX,Y\n", contains="Missing: category")

	def test_manager_only(self):
		url = upload(self.assets_csv([phones(), "S", "A", imei(730), "Company", "", self.loc, ""]))
		for user in (CLERK_USER, HOLDER):
			self.assertRefused(as_user, user, count_day.dry_run, "assets", url)
			self.assertRefused(as_user, user, count_day.import_file, "assets", url)
			self.assertRefused(as_user, user, count_day.templates)

	def test_template_download(self):
		frappe.local.response = frappe._dict()
		as_user(MANAGER_USER, count_day.download_template, "lines")
		self.assertTrue(frappe.local.response.filecontent.startswith("number,holder,sim_type"))
		self.assertEqual(count_day.parse("lines", frappe.local.response.filecontent), [])  # example row is skipped


class TestLinesAccountsBulk(CountDayCase):
	def test_line_issued_inside_a_phone_and_active(self):
		as_user(MANAGER_USER, count_day.import_file, "assets", upload(self.assets_csv(
			[phones(), "Samsung", "A15", imei(740), "Company", "", self.loc, HOLDER])))
		phone = self.created("imei_1", imei(740))
		csv = (f"number,network,status,holder,device,slot\n0772600101,MTN,Active,{HOLDER},{phone},Slot 1\n"
			"0772600102,MTN,Off,,,\n")
		r = as_user(MANAGER_USER, count_day.import_file, "lines", upload(csv))
		self.assertTrue(r["kept"], r)
		line = state(LINE, "+256772600101")
		self.assertEqual((line["status"], line["holder"], line["in_device"], line["in_slot"]),
			("Active", HOLDER, phone, "Slot 1"))
		self.assertEqual(state(LINE, "+256772600102")["status"], "Off")

	def test_line_errors(self):
		csv = ("number,network,status,holder,device,slot\n0772600103,MTN,Busy,,,\n0772600104,MTN,Off,,VTX-NOPE-9999,Slot 1\n"
			"0772600105,MTN,Off,,,\n0772600105,MTN,Off,,,\n")
		r = as_user(MANAGER_USER, count_day.dry_run, "lines", upload(csv))
		self.assertEqual([e["line"] for e in r["errors"]], [2, 3, 4, 5])
		self.assertIn("appears twice in this file, lines 4 and 5", r["errors"][2]["error"])

	def test_accounts_by_tag_and_byod_owner_name(self):
		as_user(MANAGER_USER, count_day.import_file, "assets", upload(self.assets_csv(
			[phones(), "Samsung", "A15", imei(750), "Company", "", self.loc, ""],
			[phones(), "iPhone", "12", imei(751), "Personal (BYOD)", "Jane Testperson", self.loc, ""])))
		as_user(MANAGER_USER, count_day.import_file, "lines", upload("number,network\n0772600106,MTN\n"))
		company = self.created("imei_1", imei(750))
		csv = ("line,app,running_on,activated_using_person,activated_using_device,status,pin_held_by_it\n"
			f"0772600106,WhatsApp,{company},Jane Testperson,Jane Testperson,Running,yes\n"
			"0772600999,WhatsApp,,Jane,,Running,\n")
		r = as_user(MANAGER_USER, count_day.dry_run, "accounts", upload(csv))
		self.assertEqual([e["line"] for e in r["errors"]], [3])
		as_user(MANAGER_USER, count_day.import_file, "accounts", upload(csv.rsplit("\n", 2)[0] + "\n"))
		acc = frappe.get_doc("Line Account", {"line": "+256772600106"})
		self.assertEqual((acc.running_on, acc.activated_using_device, acc.pin_held_by_it),
			(company, self.created("imei_1", imei(751)), 1))

	def test_bulk_stock_new_and_existing_items(self):
		existing = bulk_item("_Test Inv Count Cable")
		bulk_cat = category("_Test Inv Bulk", "Bulk")
		csv = (f"item_name,category,unit,reorder_level,location,qty\n{existing},,,,{self.loc},5\n"
			f"_Test Inv Count Charger,{bulk_cat},pcs,3,{self.loc},7\n_Test Inv Count Bad,{bulk_cat},,,{self.loc},2.5\n")
		r = as_user(MANAGER_USER, count_day.dry_run, "bulk", upload(csv))
		self.assertEqual([e["line"] for e in r["errors"]], [4])
		self.assertFalse(frappe.db.exists("Bulk Item", "_Test Inv Count Charger"))
		as_user(MANAGER_USER, count_day.import_file, "bulk", upload(csv.rsplit("\n", 2)[0] + "\n"))
		self.assertEqual((stock(existing, self.loc), stock("_Test Inv Count Charger", self.loc)), (5, 7))


class TestLineStatuses(CountDayCase):
	HEAD = "number,network,status,blocked_on,blocked_reason\n"

	def test_blocked_and_disconnected_lines_through_movements(self):
		csv = self.HEAD + ("0772600201,MTN,Blocked,2026-11-20,Banned by WhatsApp\n0772600202,Airtel,Disconnected,,\n"
			"0772600203,MTN,Off,,\n")
		r = as_user(MANAGER_USER, count_day.import_file, "lines", upload(csv))
		self.assertTrue(r["kept"], r)
		blocked = state(LINE, "+256772600201")
		self.assertEqual((blocked["status"], str(blocked["blocked_on"]), blocked["blocked_reason"]),
			("Blocked", "2026-11-20", "Banned by WhatsApp"))
		self.assertEqual(state(LINE, "+256772600202")["status"], "Disconnected")
		history = frappe.db.sql("""select m.movement_type, date(m.posting_datetime) from `tabInventory Movement` m
			join `tabInventory Movement Item` i on i.parent = m.name where i.item = %s and m.docstatus = 1""",
			"+256772600201")
		self.assertEqual([(t, str(d)) for t, d in history], [("Mark blocked", "2026-11-20")])

	def test_line_status_errors(self):
		csv = self.HEAD + ("0772600204,MTN,Blocked,,No reason date\n0772600205,MTN,Blocked,2026-11-20,\n"
			"0772600206,MTN,Off,2026-11-20,Why\n0772600207,MTN,Blocked,2099-01-01,Future\n"
			"0772600208,MTN,Lost,,\n0772600209,MTN,Blocked,20/11/2026x,Bad date\n")
		r = as_user(MANAGER_USER, count_day.dry_run, "lines", upload(csv))
		# a Blocked line without a date or reason is blocked on the import day "at count day"
		self.assertEqual([e["line"] for e in r["errors"]], [4, 5, 6, 7])

	def test_accounts_accept_banned_and_restricted(self):
		as_user(MANAGER_USER, count_day.import_file, "lines", upload("number,network\n0772600210,MTN\n"))
		csv = ("line,app,activated_using_person,status\n0772600210,WhatsApp,Jane,Banned\n"
			"0772600210,Telegram,Jane,Restricted\n0772600210,Gmail,Jane,Sleeping\n")
		r = as_user(MANAGER_USER, count_day.dry_run, "accounts", upload(csv))
		self.assertEqual([e["line"] for e in r["errors"]], [4])
		as_user(MANAGER_USER, count_day.import_file, "accounts", upload(csv.rsplit("\n", 2)[0] + "\n"))
		self.assertEqual(sorted(frappe.get_all("Line Account", filters={"line": "+256772600210"}, pluck="status")),
			["Banned", "Restricted"])


class TestPreparedFiles(CountDayCase):
	"""The four files exactly as prepared for count day: phones by label, people by full name, +44 numbers,
	a BYOD phone holding several eSIMs."""

	def setUp(self):
		super().setUp()
		frappe.db.set_value("User", HOLDER, {"first_name": "Jane", "last_name": "Countday"})
		frappe.db.set_value("User", HOLDER, "full_name", "Jane Countday")

	ASSETS = ("label,category,make,model,ownership,byod_owner_name,holder,location,condition,purchase_price,currency,"
		"purchase_date,supplier,note\n"
		"SCR-01,{cat},Samsung,A15,Company,,Jane Countday,{loc},Good,650000,,2026-01-15,_Test Inv Count Shop,\n"
		"SCR-02,{cat},Tecno,Spark 20,Company,,,{loc},Fair,,,,,spare\n"
		"FAVEN-PHONE,{cat},Apple,iPhone 13,Personal (BYOD),Faven Countday,Jane Countday,{loc},Good,,,,,own phone\n")
	LINES = ("number,holder,sim_type,network,status,registered_under,purpose,in_device,slot,note\n"
		"07700 900201,Jane Countday,Physical SIM,EE,Active,Vertex International,,SCR-01,Slot 1,\n"
		"+447700900202,Jane Countday,eSIM,,Active,Faven Countday,,FAVEN-PHONE,eSIM,\n"
		"447700900203,,eSIM,Three,Active,Vertex International,,FAVEN-PHONE,eSIM,\n"
		"07700900204,,eSIM,giffgaff,Off,,,FAVEN-PHONE,eSIM,\n"
		"0772900205,,Physical SIM,MTN,Blocked,,,,,\n")
	ACCOUNTS = ("number,app,running_on,activated_using_person,activated_using_device,status,pin_held_by_it,note\n"
		"07700900201,WhatsApp,SCR-01,Faven Countday,FAVEN-PHONE,Running,Yes,\n"
		"+447700900202,WhatsApp Business,FAVEN-PHONE,Unknown,,Running,No,\n"
		"07700900203,Telegram,,,,Logged out,,\n")

	def test_prepared_files_import_as_is(self):
		cat = phones()
		r = as_user(MANAGER_USER, count_day.import_file, "assets", upload(self.ASSETS.format(cat=cat, loc=self.loc)))
		self.assertTrue(r["kept"], r)
		scr1 = frappe.db.get_value(ASSET, {"label": "SCR-01"})
		byod = frappe.db.get_value(ASSET, {"label": "FAVEN-PHONE"})
		self.assertEqual((state(ASSET, scr1)["holder"], frappe.db.get_value(ASSET, scr1, "supplier")),
			(HOLDER, "_Test Inv Count Shop"))
		self.assertTrue(frappe.db.exists("Inventory Supplier", "_Test Inv Count Shop"))
		self.assertEqual(frappe.db.get_value(ASSET, scr1, "currency"), "UGX")
		self.assertEqual(state(ASSET, byod)["status"], "In store")  # a BYOD phone is never issued
		from vertex_inventory.tests.utils import frozen

		with frozen("2026-12-10 10:00:00"):
			r = as_user(MANAGER_USER, count_day.import_file, "lines", upload(self.LINES))
		self.assertTrue(r["kept"], r)
		self.assertEqual(state(LINE, "+447700900201")["in_device"], scr1)
		esims = frappe.get_all(LINE, filters={"in_device": byod, "in_slot": "eSIM"}, pluck="name", order_by="name")
		self.assertEqual(esims, ["+447700900202", "+447700900203", "+447700900204"])
		blocked = state(LINE, "+256772900205")
		self.assertEqual((blocked["status"], blocked["blocked_reason"], str(blocked["blocked_on"])),
			("Blocked", "Blocked at count day", "2026-12-10"))
		self.assertEqual(state(LINE, "+447700900203")["holder_type"], "Store")
		r = as_user(MANAGER_USER, count_day.import_file, "accounts", upload(self.ACCOUNTS))
		self.assertTrue(r["kept"], r)
		acc = frappe.get_doc("Line Account", {"line": "+447700900201"})
		self.assertEqual((acc.running_on, acc.activated_using_device, acc.pin_held_by_it), (scr1, byod, 1))
		self.assertEqual(frappe.db.get_value("Line Account", {"line": "+447700900203"}, "activated_using_person"),
			"Unknown")

	def test_row_errors_name_the_person_and_the_repeat(self):
		csv = ("number,holder,sim_type,network,status,registered_under,purpose,in_device,slot,note\n"
			"07700900211,Nobody Atall,eSIM,Nonet,Busy,,,NO-SUCH,eSIM,\n"
			"07700900212,,,,,,,,,\n+447700900212,,,,,,,,,\n")
		r = as_user(MANAGER_USER, count_day.dry_run, "lines", upload(csv))
		first = r["errors"][0]["error"]
		for bit in ("No active user called Nobody Atall", "No network Nonet", "Busy is not a status",
				"No phone with label or tag NO-SUCH"):
			self.assertIn(bit, first)
		self.assertIn("appears twice in this file, lines 3 and 4", r["errors"][1]["error"])
