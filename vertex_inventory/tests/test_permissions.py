# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Roles: who reads what, who sees prices, and Team Leads seeing only their team."""

import frappe

from vertex_inventory.tests.utils import (
	InventoryTestCase, make_asset, make_line, make_team, make_user, movement,
)

MANAGER = "inv.manager@example.com"
APPROVER = "inv.approver@example.com"
CLERK = "inv.clerk@example.com"
LEAD = "inv.lead@example.com"
LEAD_NO_TEAM = "inv.lonelead@example.com"
STAFF = "inv.staff@example.com"
OTHER = "inv.other@example.com"


def give(doctype, name, **values):
	with movement():
		frappe.get_doc(doctype, name).update(values).save()


def visible(doctype, user):
	frappe.set_user(user)
	try:
		return set(frappe.get_list(doctype, pluck="name"))
	finally:
		frappe.set_user("Administrator")


class TestPrices(InventoryTestCase):
	def setUp(self):
		super().setUp()
		make_user(MANAGER, "Inventory Manager")
		make_user(APPROVER, "Inventory Approver")
		make_user(CLERK, "Inventory Clerk")
		self.asset = make_asset(purchase_price=850000)
		self.line = make_line("0772000041", monthly_airtime_budget=20000)

	def read_as(self, user, doctype, name):
		frappe.set_user(user)
		try:
			return frappe.client.get(doctype, name)
		finally:
			frappe.set_user("Administrator")

	def test_clerk_cannot_read_purchase_price(self):
		doc = self.read_as(CLERK, "Inventory Asset", self.asset.name)
		self.assertFalse(doc.get("purchase_price"))
		self.assertFalse(self.read_as(CLERK, "Phone Line", self.line.name).get("monthly_airtime_budget"))
		frappe.set_user(CLERK)
		self.assertNotIn(1, frappe.get_meta("Inventory Asset").get_permlevel_access("read"))
		# nor through a list / report query
		rows = frappe.get_list("Inventory Asset", fields=["name", "purchase_price"],
			filters={"name": self.asset.name})
		self.assertTrue(rows)
		self.assertFalse(rows[0].get("purchase_price"))

	def test_manager_and_approver_read_price(self):
		self.assertEqual(self.read_as(MANAGER, "Inventory Asset", self.asset.name).purchase_price, 850000)
		self.assertEqual(self.read_as(APPROVER, "Inventory Asset", self.asset.name).purchase_price, 850000)
		self.assertEqual(self.read_as(APPROVER, "Phone Line", self.line.name).monthly_airtime_budget, 20000)

	def test_clerk_and_approver_rights(self):
		for doctype in ("Inventory Asset", "Phone Line", "Line Account", "Bulk Item", "Inventory Supplier"):
			self.assertTrue(frappe.has_permission(doctype, "create", user=CLERK), doctype)
			self.assertTrue(frappe.has_permission(doctype, "write", user=CLERK), doctype)
		for doctype in ("Inventory Category", "Inventory Location", "Kit Template", "Inventory Settings"):
			self.assertTrue(frappe.has_permission(doctype, "read", user=CLERK), doctype)
			self.assertFalse(frappe.has_permission(doctype, "write", user=CLERK), doctype)
		self.assertFalse(frappe.has_permission("Inventory Asset", "write", user=APPROVER))
		self.assertTrue(frappe.has_permission("Line Account", "read", user=APPROVER))

	def test_only_manager_exports_or_deletes(self):
		doctypes = ("Inventory Asset", "Phone Line", "Line Account", "Bulk Item", "Kit Template",
			"Inventory Category", "Inventory Location", "Inventory Supplier")
		for doctype in doctypes:
			self.assertTrue(frappe.has_permission(doctype, "export", user=MANAGER), doctype)
			self.assertTrue(frappe.has_permission(doctype, "delete", user=MANAGER), doctype)
			for user in (APPROVER, CLERK):
				self.assertFalse(frappe.has_permission(doctype, "export", user=user), (doctype, user))
				self.assertFalse(frappe.has_permission(doctype, "delete", user=user), (doctype, user))
		for perm in frappe.get_all("DocPerm", filters={"export": 1, "parent": ("in", doctypes)},
				fields=["parent", "role"]):
			self.assertEqual(perm.role, "Inventory Manager", perm)


class TestScope(InventoryTestCase):
	def setUp(self):
		super().setUp()
		make_user(LEAD, "Inventory Team Lead")
		make_user(LEAD_NO_TEAM, "Inventory Team Lead")
		make_user(STAFF)
		make_user(OTHER)
		make_user(CLERK, "Inventory Clerk")
		self.team = make_team("_Test Inv Team A", lead=LEAD)
		self.other_team = make_team("_Test Inv Team B")
		self.ours = make_asset().name
		self.theirs = make_asset().name
		self.staffs = make_asset().name
		self.loose = make_asset().name
		give("Inventory Asset", self.ours, status="Issued", holder_type="Team", team=self.team)
		give("Inventory Asset", self.theirs, status="Issued", holder_type="Team", team=self.other_team)
		give("Inventory Asset", self.staffs, status="Issued", holder_type="Person", holder=STAFF,
			team=self.other_team)
		self.our_line = make_line("0772000051").name
		self.their_line = make_line("0772000052").name
		give("Phone Line", self.our_line, holder_type="Team", team=self.team)
		give("Phone Line", self.their_line, holder_type="Person", holder=STAFF, team=self.other_team)

	def test_team_lead_sees_only_their_team(self):
		seen = visible("Inventory Asset", LEAD)
		self.assertIn(self.ours, seen)
		self.assertTrue(seen.isdisjoint({self.theirs, self.staffs, self.loose}))
		lines = visible("Phone Line", LEAD)
		self.assertIn(self.our_line, lines)
		self.assertNotIn(self.their_line, lines)
		self.assertTrue(frappe.has_permission("Inventory Asset", doc=self.ours, user=LEAD))
		self.assertFalse(frappe.has_permission("Inventory Asset", doc=self.theirs, user=LEAD))
		self.assertFalse(frappe.has_permission("Inventory Asset", "write", doc=self.ours, user=LEAD))

	def test_team_lead_without_team_sees_only_own(self):
		give("Inventory Asset", self.loose, holder_type="Person", holder=LEAD_NO_TEAM)
		self.assertEqual(visible("Inventory Asset", LEAD_NO_TEAM), {self.loose})

	def test_user_sees_only_what_they_hold(self):
		self.assertEqual(visible("Inventory Asset", STAFF), {self.staffs})
		self.assertEqual(visible("Phone Line", STAFF), {self.their_line})
		self.assertEqual(visible("Inventory Asset", OTHER), set())
		self.assertTrue(frappe.has_permission("Inventory Asset", doc=self.staffs, user=STAFF))
		self.assertFalse(frappe.has_permission("Inventory Asset", doc=self.ours, user=STAFF))
		self.assertFalse(frappe.has_permission("Inventory Asset", "write", doc=self.staffs, user=STAFF))
		self.assertFalse(frappe.has_permission("Line Account", "read", user=STAFF))
		frappe.set_user(STAFF)
		self.assertRaises(frappe.PermissionError, frappe.client.get, "Inventory Asset", self.ours)
		self.assertFalse(frappe.client.get("Inventory Asset", self.staffs).get("purchase_price"))

	def test_clerk_sees_all(self):
		self.assertTrue({self.ours, self.theirs, self.staffs, self.loose} <= visible("Inventory Asset", CLERK))
