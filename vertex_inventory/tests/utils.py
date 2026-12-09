# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Shared helpers for the inventory tests. Nothing here names a live team: tests make their own."""

import json
from contextlib import contextmanager

import frappe
from frappe.tests.utils import FrappeTestCase

from vertex_inventory.validators import luhn_ok


class InventoryTestCase(FrappeTestCase):
	"""Every test starts as Administrator and is rolled back afterwards."""

	def setUp(self):
		frappe.set_user("Administrator")
		frappe.flags.inventory_movement = False

	def tearDown(self):
		frappe.flags.inventory_movement = False
		frappe.set_user("Administrator")
		frappe.local.form_dict = frappe._dict()
		frappe.db.rollback()


@contextmanager
def movement():
	"""What a Phase 2 inventory movement will do around its saves."""
	frappe.flags.inventory_movement = True
	try:
		yield
	finally:
		frappe.flags.inventory_movement = False


def imei(seed: int) -> str:
	"""A valid 15-digit IMEI built from `seed`."""
	base = f"35{seed:012d}"
	return next(base + str(d) for d in range(10) if luhn_ok(base + str(d)))


def category(name: str, tracking: str, prefix: str | None = None, slots: int = 0) -> str:
	"""The category with tag `prefix` (or `name`), made if missing."""
	if prefix and (existing := frappe.db.get_value("Inventory Category", {"tag_prefix": prefix})):
		return existing
	if frappe.db.exists("Inventory Category", name):
		return name
	return frappe.get_doc({
		"doctype": "Inventory Category", "category_name": name, "tracking": tracking,
		"tag_prefix": prefix, "default_sim_slots": slots,
	}).insert().name


def phones() -> str:
	return category("Phones", "Asset", "PH", 2)


def laptops() -> str:
	return category("Laptops", "Asset", "LT")


def location(name: str = "_Test Inv Store") -> str:
	if not frappe.db.exists("Inventory Location", name):
		frappe.get_doc({"doctype": "Inventory Location", "location_name": name}).insert()
	return name


def make_asset(**kw):
	return frappe.get_doc({"doctype": "Inventory Asset", "category": phones(), "make": "Test", **kw}).insert()


def make_line(number: str, **kw):
	return frappe.get_doc({"doctype": "Phone Line", "number": number, "network": "MTN", **kw}).insert()


def make_user(email: str, *roles: str) -> str:
	if not frappe.db.exists("User", email):
		frappe.get_doc({
			"doctype": "User", "email": email, "first_name": email.split("@")[0],
			"send_welcome_email": 0, "roles": [{"role": r} for r in roles],
		}).insert(ignore_permissions=True)
	frappe.clear_cache(user=email)
	return email


def make_team(name: str, lead: str | None = None) -> str:
	if not frappe.db.exists("Team", name):
		frappe.get_doc({"doctype": "Team", "team_name": name, "team_lead": lead, "active": 1}).insert(
			ignore_permissions=True)
	return name


def rest_update(doctype: str, name: str, data: dict):
	"""PUT /api/resource/<doctype>/<name>, as the REST API runs it."""
	from frappe.api.v1 import update_doc

	frappe.local.form_dict = frappe._dict(data=json.dumps(data))
	return update_doc(doctype, name)


# movements ----------------------------------------------------------------------------------
APPROVER_USER = "inv.approver@example.com"
CLERK_USER = "inv.clerk@example.com"
MANAGER_USER = "inv.manager@example.com"


def move(movement_type: str, items, submit: bool = True, **header):
	"""Make (and by default submit) a movement; items are names or row dicts."""
	from vertex_inventory.movement_rules import RULES, item_types

	rows = [dict(i) if isinstance(i, dict) else {"item": i} for i in items]
	for row in rows:
		row.setdefault("item_type", item_types(RULES[movement_type])[0])
	doc = frappe.get_doc({"doctype": "Inventory Movement", "movement_type": movement_type, "items": rows, **header})
	doc.insert()
	if submit:
		doc.submit()
	return doc


def approve_as(name: str, user: str = APPROVER_USER):
	from vertex_inventory.vertex_inventory.doctype.inventory_movement.inventory_movement import approve

	make_user(user, "Inventory Approver")
	current = frappe.session.user
	frappe.set_user(user)
	try:
		approve(name)
	finally:
		frappe.set_user(current)


def force(doctype: str, name: str, **values):
	"""Put an item straight into a state (test setup only)."""
	from vertex_inventory.movement_engine import save_record

	save_record(doctype, name, values)


def state(doctype: str, name: str) -> dict:
	from vertex_inventory.movement_engine import snapshot

	return snapshot(doctype, name, lock=False)


def bulk_item(name: str = "_Test Inv Cable") -> str:
	if not frappe.db.exists("Bulk Item", name):
		frappe.get_doc({"doctype": "Bulk Item", "item_name": name,
			"category": category("_Test Inv Bulk", "Bulk")}).insert()
	return name


def stock(item: str, loc: str) -> int:
	return int(frappe.db.get_value("Bulk Item Stock", {"parent": item, "location": loc}, "qty") or 0)


@contextmanager
def frozen(moment: str):
	"""Freeze Frappe's clock at `moment`, ticking from there (freezegun is not installed on this bench).

	`moment` is a wall-clock time in the site's System Settings time zone, or an ISO time with an
	offset (e.g. "...+00:00") for a fixed instant. frappe.utils.now_datetime() (and so now(),
	nowdate(), creation stamps) then returns that instant in whatever the system time zone is at
	the moment of the call, so changing the time zone inside the block is honoured."""
	import pytz
	from unittest.mock import patch

	import frappe.utils.data as data

	instant = data.get_datetime(moment) if "+" in moment[10:] or moment.endswith("Z") else None
	if instant is None:
		instant = pytz.timezone(data.get_system_timezone()).localize(data.get_datetime(moment))
	instant = instant.astimezone(pytz.utc)

	started = data.datetime.datetime.now(pytz.utc)

	def convert(utc_now):  # the clock ticks on from the frozen moment, so saves stay in order
		return (instant + (utc_now - started)).astimezone(pytz.timezone(data.get_system_timezone()))

	with patch.object(data, "convert_utc_to_system_timezone", convert):
		yield
