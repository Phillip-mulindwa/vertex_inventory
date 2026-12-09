# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Unique identifiers, IMEI checks, number format, one Running account, asset tags."""

import frappe

from vertex_inventory.tests.utils import (
	InventoryTestCase, category, imei, laptops, make_asset, make_line, phones,
)
from vertex_inventory.validators import luhn_ok

DUPLICATE = (frappe.UniqueValidationError, frappe.DuplicateEntryError)


class TestIdentifiers(InventoryTestCase):
	def test_duplicate_serial_refused(self):
		make_asset(serial_no="SN-INV-1")
		self.assertRaises(DUPLICATE, make_asset, serial_no="SN-INV-1")
		self.assertRaises(DUPLICATE, make_asset, serial_no="  SN-INV-1 ")

	def test_duplicate_imei_refused(self):
		make_asset(imei_1=imei(1), imei_2=imei(2))
		self.assertRaises(DUPLICATE, make_asset, imei_1=imei(1))
		self.assertRaises(DUPLICATE, make_asset, imei_1=imei(2))  # across columns too
		self.assertRaises(DUPLICATE, make_asset, imei_1=imei(3), imei_2=imei(1))
		self.assertRaises(frappe.ValidationError, make_asset, imei_1=imei(4), imei_2=imei(4))

	def test_blanks_are_null_and_many_allowed(self):
		a = make_asset(serial_no="", imei_1="  ")
		b = make_asset(serial_no=None, imei_1="")
		for name in (a.name, b.name):
			row = frappe.db.get_value("Inventory Asset", name, ["serial_no", "imei_1", "imei_2"], as_dict=True)
			self.assertEqual(row, {"serial_no": None, "imei_1": None, "imei_2": None})
		x = make_line("0772000011", iccid="")
		y = make_line("0772000012")
		self.assertIsNone(frappe.db.get_value("Phone Line", x.name, "iccid"))
		self.assertIsNone(frappe.db.get_value("Phone Line", y.name, "iccid"))

	def test_database_indexes_refuse_duplicates(self):
		for doctype, columns in (("Inventory Asset", ("serial_no", "imei_1", "imei_2")),
				("Phone Line", ("number", "iccid"))):
			unique = {r.Column_name for r in frappe.db.sql(
				f"show index from `tab{doctype}` where Non_unique = 0", as_dict=True)}
			self.assertTrue(set(columns) <= unique, f"{doctype} lacks unique indexes on {set(columns) - unique}")
		a = make_asset(imei_1=imei(21))
		b = make_asset()
		with self.assertRaises(Exception) as ctx:
			frappe.db.sql("update `tabInventory Asset` set imei_1 = %s where name = %s", (imei(21), b.name))
		self.assertTrue(frappe.db.is_unique_key_violation(ctx.exception))
		self.assertNotEqual(a.name, b.name)

	def test_duplicate_iccid_and_number_refused(self):
		make_line("0772000013", iccid="8925601000000000001")
		self.assertRaises(DUPLICATE, make_line, "0772000014", iccid="8925601000000000001")
		self.assertRaises(DUPLICATE, make_line, "+256772000013")
		self.assertRaises(DUPLICATE, make_line, "0772 000 013")


class TestImei(InventoryTestCase):
	def test_luhn(self):
		self.assertTrue(luhn_ok("490154203237518"))
		self.assertFalse(luhn_ok("490154203237519"))

	def test_invalid_imei_refused(self):
		good = imei(31)
		bad_check = good[:-1] + str((int(good[-1]) + 1) % 10)
		for value in (good[:-1], good + "0", bad_check, "35ABCDEFGHIJKLM"):
			self.assertRaises(frappe.ValidationError, make_asset, imei_1=value)
			self.assertRaises(frappe.ValidationError, make_asset, imei_2=value)
		self.assertEqual(make_asset(imei_1=good).imei_1, good)


class TestPhoneLine(InventoryTestCase):
	def test_local_number_saved_international(self):
		line = make_line("0772123456")
		self.assertEqual((line.name, line.number), ("+256772123456", "+256772123456"))
		self.assertEqual(frappe.db.get_value("Phone Line", "+256772123456", "number"), "+256772123456")

	def test_other_forms(self):
		from vertex_inventory.validators import normalise_number as n

		self.assertEqual(n("+256 772-123-456"), "+256772123456")
		self.assertEqual(n("256772123456"), "+256772123456")
		self.assertEqual(n("772123456"), "+256772123456")
		self.assertEqual(n("07700900123", "UK"), "+447700900123")
		for bad in ("07721234", "+2567721234567", "abc", ""):
			self.assertRaises(frappe.ValidationError, n, bad)

	def test_registered_under_takes_names_only(self):
		self.assertRaises(frappe.ValidationError, make_line, "0772000021", registered_under="CM12345678ABCD")
		self.assertRaises(frappe.ValidationError, make_line, "0772000022", registered_under="ID 1234567")
		self.assertEqual(make_line("0772000023", registered_under="Vertex International").registered_under,
			"Vertex International")


class TestLineAccount(InventoryTestCase):
	def account(self, line, app="WhatsApp", status="Running"):
		return frappe.get_doc({"doctype": "Line Account", "line": line, "app": app, "status": status,
			"activated_using_person": "Test Person"}).insert()

	def test_one_running_account_per_line_per_app(self):
		line = make_line("0772000031").name
		first = self.account(line)
		self.assertRaises(frappe.ValidationError, self.account, line)
		self.account(line, "Telegram")  # another app is fine
		self.account(line, status="Logged out")  # a stopped one is fine
		first.status = "Banned"
		first.save()
		self.account(line)  # once the first is no longer running
		self.assertRaises(frappe.ValidationError, frappe.get_doc({"doctype": "Line Account", "line": line,
			"app": "WhatsApp", "status": "Running"}).insert)  # activated_using_person is required


class TestNaming(InventoryTestCase):
	def counter(self, key: str) -> int:
		return frappe.db.get_value("Series", key, "current", order_by="name") or 0

	def test_tags(self):
		ph, lt = phones(), laptops()
		ph_prefix = frappe.db.get_value("Inventory Category", ph, "tag_prefix")
		lt_prefix = frappe.db.get_value("Inventory Category", lt, "tag_prefix")
		self.assertEqual((ph_prefix, lt_prefix), ("PH", "LT"))
		n_ph, n_lt, n_byod = self.counter("VTX-PH-"), self.counter("VTX-LT-"), self.counter("BYOD-")

		# on a site with no assets yet these are VTX-PH-0001, VTX-PH-0002, VTX-LT-0001, BYOD-0001
		self.assertEqual(make_asset(category=ph).name, f"VTX-PH-{n_ph + 1:04d}")
		second = make_asset(category=ph)
		self.assertEqual(second.name, f"VTX-PH-{n_ph + 2:04d}")
		self.assertEqual(make_asset(category=lt).name, f"VTX-LT-{n_lt + 1:04d}")
		byod = make_asset(category=ph, ownership="Personal (BYOD)", byod_owner_name="Jane Staff")
		self.assertEqual(byod.name, f"BYOD-{n_byod + 1:04d}")

		# numbers are never reused, even when the latest is deleted
		frappe.delete_doc("Inventory Asset", second.name)
		self.assertEqual(make_asset(category=ph).name, f"VTX-PH-{n_ph + 3:04d}")

	def test_fresh_counters_start_at_0001(self):
		frappe.db.delete("Series", {"name": ("in", ["VTX-ZZ-", "BYOD-"])})
		zz = category("_Test Inv Gadgets", "Asset", "ZZ")
		self.assertEqual(make_asset(category=zz).name, "VTX-ZZ-0001")
		self.assertEqual(make_asset(category=zz).name, "VTX-ZZ-0002")
		if not frappe.db.exists("Inventory Asset", "BYOD-0001"):
			byod = make_asset(ownership="Personal (BYOD)", byod_owner_name="Jane Staff")
			self.assertEqual(byod.name, "BYOD-0001")

	def test_byod_needs_owner_not_purchase(self):
		self.assertRaises(frappe.ValidationError, make_asset, ownership="Personal (BYOD)")
		byod = make_asset(ownership="Personal (BYOD)", byod_owner_name="Jane Staff")
		self.assertFalse(byod.purchase_price)

	def test_category_rules(self):
		self.assertRaises(frappe.ValidationError, make_asset, category=category("_Test Inv Bulk", "Bulk"))
		self.assertRaises(frappe.ValidationError, category, "_Test Inv Bad", "Asset", "ph1")
		self.assertRaises(frappe.ValidationError, frappe.get_doc({"doctype": "Inventory Category",
			"category_name": "_Test Inv NoPrefix", "tracking": "Asset"}).insert)

	def test_sim_slots_and_currency_defaults(self):
		asset = make_asset(category=phones())
		self.assertEqual(asset.sim_slots, frappe.db.get_value("Inventory Category", phones(), "default_sim_slots"))
		self.assertEqual(asset.currency, frappe.db.get_single_value("Inventory Settings", "default_currency"))


class TestPartAFixes(InventoryTestCase):
	def test_category_and_ownership_set_only_once(self):
		asset = make_asset(category=phones())
		for field, value in (("category", laptops()), ("ownership", "Personal (BYOD)")):
			doc = frappe.get_doc("Inventory Asset", asset.name)
			doc.set(field, value)
			doc.byod_owner_name = "Jane Staff"
			self.assertRaises(frappe.CannotChangeConstantError, doc.save)
		self.assertRaises(frappe.CannotChangeConstantError, frappe.client.set_value,
			"Inventory Asset", asset.name, "category", laptops())

	def test_line_currency_from_settings(self):
		line = make_line("0772000061", monthly_airtime_budget=15000)
		self.assertEqual(line.currency, frappe.db.get_single_value("Inventory Settings", "default_currency"))
		self.assertEqual(frappe.get_meta("Phone Line").get_field("monthly_airtime_budget").options, "currency")
		self.assertEqual(make_line("0772000062", currency="USD").currency, "USD")

	def test_track_changes_on_every_doctype(self):
		for name in frappe.get_all("DocType", filters={"module": "Vertex Inventory", "istable": 0}, pluck="name"):
			self.assertTrue(frappe.get_meta(name).track_changes, name)


class TestActivatedNumbers(InventoryTestCase):
	def test_asset_lists_numbers_activated_on_it_and_where_the_sim_is(self):
		from vertex_inventory.tests.utils import make_user, move
		from vertex_inventory.vertex_inventory.doctype.inventory_asset.inventory_asset import activated_numbers

		holder = make_user("inv.activated@example.com")
		byod = make_asset(ownership="Personal (BYOD)", byod_owner_name="Jane Doe").name
		other_phone = make_asset().name
		in_phone, loose = make_line("0772900101").name, make_line("0772900102").name
		move("Insert SIM", [{"item_type": "Phone Line", "item": in_phone, "device": other_phone, "slot": "Slot 2"}])
		move("Issue line", [loose], to_holder_type="Person", to_user=holder)
		for line, app in ((in_phone, "WhatsApp"), (loose, "Telegram")):
			frappe.get_doc({"doctype": "Line Account", "line": line, "app": app, "status": "Running",
				"activated_using_person": "Jane Doe", "activated_using_device": byod, "running_on": other_phone}).insert()
		got = {r.line: r for r in activated_numbers(byod)}
		self.assertEqual(set(got), {in_phone, loose})
		self.assertEqual(got[in_phone].sim_now, f"In {other_phone}, Slot 2")
		self.assertEqual(got[loose].sim_now, f"Loose, with {holder}")
		self.assertEqual(got[in_phone].running_on, other_phone)
		self.assertEqual(activated_numbers(other_phone), [])
		doc = frappe.get_doc("Inventory Asset", byod)
		doc.run_method("onload")
		self.assertEqual(len(doc.get_onload().activated_numbers), 2)
