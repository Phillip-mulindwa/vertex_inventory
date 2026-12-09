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
