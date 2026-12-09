# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Status and custody change only through an inventory movement."""

import frappe
from frappe.utils import now_datetime

from vertex_inventory.custody import MESSAGE, MovementOnlyError
from vertex_inventory.tests.utils import (
	InventoryTestCase, location, make_asset, make_line, make_team, make_user, movement, rest_update,
)

USER = "inv.holder@example.com"


class TestNewRecords(InventoryTestCase):
	def test_new_asset_ignores_sent_status_and_holder(self):
		user = make_user(USER)
		asset = make_asset(status="Issued", holder_type="Person", holder=user, team=make_team("_Test Inv Team N"),
			location=location(), out_overnight=1, out_since=now_datetime())
		self.assertEqual((asset.status, asset.holder_type, asset.holder), ("In store", "Store", None))
		self.assertEqual((asset.team, asset.location, asset.out_overnight, asset.out_since), (None, None, 0, None))
		saved = frappe.db.get_value("Inventory Asset", asset.name, ["status", "holder_type", "holder"], as_dict=True)
		self.assertEqual(saved, {"status": "In store", "holder_type": "Store", "holder": None})

	def test_new_asset_starts_in_store_even_in_a_movement(self):
		with movement():
			asset = make_asset(status="Issued", holder_type="Person", holder=make_user(USER), location=location())
		self.assertEqual((asset.status, asset.holder_type, asset.holder), ("In store", "Store", None))
		self.assertEqual(asset.location, location())  # a movement may place it on creation

	def test_new_asset_via_rest_insert(self):
		doc = frappe.client.insert({"doctype": "Inventory Asset", "category": "Phones", "status": "Retired",
			"holder_type": "Team", "holder": "Administrator"})
		self.assertEqual((doc["status"], doc["holder_type"], doc["holder"]), ("In store", "Store", None))

	def test_new_line_defaults(self):
		asset = make_asset()
		line = make_line("0772000001", status="Active", holder_type="Person", holder=make_user(USER),
			team=make_team("_Test Inv Team N"), location_kind="In phone", in_device=asset.name, in_slot="Slot 1",
			last_top_up="2026-12-01", last_checked_working="2026-12-01", blocked_on="2026-12-01",
			blocked_reason="x")
		self.assertEqual(line.status, "Off")
		self.assertEqual((line.holder_type, line.holder, line.team), ("Store", None, None))
		self.assertEqual((line.location_kind, line.in_device, line.in_slot), ("Loose", None, None))
		self.assertEqual((line.last_top_up, line.last_checked_working, line.blocked_on, line.blocked_reason),
			(None, None, None, None))


class TestAssetEdits(InventoryTestCase):
	def assertRefused(self, fn):
		with self.assertRaises(MovementOnlyError) as ctx:
			fn()
		self.assertIn(MESSAGE, str(ctx.exception))

	def test_status_and_holder_need_a_movement(self):
		asset = make_asset()
		user = make_user(USER)
		for field, value in (("status", "Issued"), ("holder", user), ("holder_type", "Person"),
				("location", location()), ("out_overnight", 1), ("out_since", now_datetime()),
				("team", make_team("_Test Inv Team N"))):
			doc = frappe.get_doc("Inventory Asset", asset.name)
			doc.set(field, value)
			self.assertRefused(doc.save)

	def test_set_value_is_refused(self):
		asset = make_asset()
		self.assertRefused(lambda: frappe.client.set_value("Inventory Asset", asset.name, "status", "Issued"))
		self.assertRefused(lambda: frappe.client.set_value("Inventory Asset", asset.name,
			{"holder": make_user(USER), "holder_type": "Person"}))
		self.assertEqual(frappe.db.get_value("Inventory Asset", asset.name, "status"), "In store")

	def test_rest_update_is_refused(self):
		asset = make_asset()
		self.assertRefused(lambda: rest_update("Inventory Asset", asset.name, {"status": "Lost or stolen"}))

	def test_movement_can_change_them(self):
		asset = make_asset()
		user = make_user(USER)
		with movement():
			frappe.client.set_value("Inventory Asset", asset.name,
				{"status": "Issued", "holder_type": "Person", "holder": user, "out_since": now_datetime()})
		saved = frappe.db.get_value("Inventory Asset", asset.name, ["status", "holder"], as_dict=True)
		self.assertEqual(saved, {"status": "Issued", "holder": user})

	def test_ordinary_edits_still_work(self):
		asset = make_asset()
		with movement():
			doc = frappe.get_doc("Inventory Asset", asset.name)
			doc.update({"status": "Issued", "out_overnight": 1, "out_since": now_datetime(), "location": location()})
			doc.save()
		frappe.client.set_value("Inventory Asset", asset.name, {"notes": "Cracked corner", "condition": "Fair"})
		self.assertEqual(frappe.db.get_value("Inventory Asset", asset.name, "condition"), "Fair")


class TestLineEdits(InventoryTestCase):
	def test_line_custody_and_status_need_a_movement(self):
		line = make_line("0772000002")
		for field, value in (("status", "Active"), ("holder_type", "Person"), ("holder", make_user(USER)),
				("location_kind", "In phone"), ("in_slot", "Slot 2"), ("last_top_up", "2026-12-01"),
				("last_checked_working", "2026-12-01"), ("blocked_on", "2026-12-01"), ("blocked_reason", "spam")):
			with self.assertRaises(MovementOnlyError):
				frappe.client.set_value("Phone Line", line.name, field, value)
		with self.assertRaises(MovementOnlyError):
			rest_update("Phone Line", line.name, {"status": "Active"})

	def test_movement_can_change_line(self):
		line = make_line("0772000003")
		asset = make_asset()
		with movement():
			frappe.client.set_value("Phone Line", line.name, {"status": "Active", "location_kind": "In phone",
				"in_device": asset.name, "in_slot": "Slot 1", "last_checked_working": "2026-12-09"})
		self.assertEqual(frappe.db.get_value("Phone Line", line.name, "in_device"), asset.name)
		frappe.client.set_value("Phone Line", line.name, "notes", "Main scraping line")  # still editable


class TestBulkStock(InventoryTestCase):
	def make_item(self, **kw):
		from vertex_inventory.tests.utils import category

		return frappe.get_doc({"doctype": "Bulk Item", "item_name": "_Test Inv Mouse",
			"category": category("_Test Inv Bulk", "Bulk"), **kw}).insert()

	def test_new_item_starts_with_no_stock(self):
		item = self.make_item(stock=[{"location": location(), "qty": 9}])
		self.assertEqual(item.stock, [])

	def test_stock_rows_need_a_movement(self):
		item = self.make_item()
		with movement():
			item.append("stock", {"location": location(), "qty": 5})
			item.save()
		row = item.stock[0].name

		item = frappe.get_doc("Bulk Item", item.name)
		item.stock[0].qty = 50
		self.assertRaises(MovementOnlyError, item.save)
		item = frappe.get_doc("Bulk Item", item.name)
		item.append("stock", {"location": location("_Test Inv Other"), "qty": 1})
		self.assertRaises(MovementOnlyError, item.save)
		self.assertRaises(MovementOnlyError, frappe.client.set_value, "Bulk Item Stock", row, "qty", 7)
		self.assertRaises(MovementOnlyError, rest_update, "Bulk Item Stock", row, {"qty": 7})
		self.assertEqual(frappe.db.get_value("Bulk Item Stock", row, "qty"), 5)

		with movement():
			frappe.client.set_value("Bulk Item Stock", row, "qty", 7)
		self.assertEqual(frappe.db.get_value("Bulk Item Stock", row, "qty"), 7)
		frappe.client.set_value("Bulk Item", item.name, "reorder_level", 3)  # other fields stay editable
