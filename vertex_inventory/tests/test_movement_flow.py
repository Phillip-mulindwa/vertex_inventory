# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Approval, acknowledgement, the kit helper, the user-disable block, who may do what, and two
people submitting on the same item at once."""

import frappe

from vertex_inventory.movement_engine import MovementError
from vertex_inventory.movement_rules import ASSET, LINE
from vertex_inventory.tests.test_movements import HOLDER, OTHER, MovementCase
from vertex_inventory.tests.utils import (
	APPROVER_USER, CLERK_USER, MANAGER_USER, InventoryTestCase, approve_as, bulk_item, category,
	laptops, make_asset, make_line, make_team, make_user, move, phones, state,
)
from vertex_inventory.vertex_inventory.doctype.inventory_movement import inventory_movement as api

LEAD = "inv.lead@example.com"


def as_user(user, fn, *args, **kw):
	current = frappe.session.user
	frappe.set_user(user)
	try:
		return fn(*args, **kw)
	finally:
		frappe.set_user(current)


def notifications(user, name):
	return frappe.get_all("Notification Log", filters={"for_user": user, "document_name": name}, pluck="subject")


class TestApproval(MovementCase):
	def setUp(self):
		super().setUp()
		make_user(CLERK_USER, "Inventory Clerk")
		make_user(APPROVER_USER, "Inventory Approver")
		make_user(MANAGER_USER, "Inventory Manager")
		self.asset = make_asset(category=category("Networking", "Asset", "RT")).name
		move("Fault found", [self.asset])

	def draft_as_clerk(self, *items):
		return as_user(CLERK_USER, move, "Retire", list(items or [self.asset]), submit=False)

	def test_clerk_cannot_approve(self):
		doc = self.draft_as_clerk()
		self.assertRefused(as_user, CLERK_USER, api.approve, doc.name, contains="Only an Inventory Approver")
		both = make_user("inv.both@example.com", "Inventory Clerk", "Inventory Approver")
		own = as_user(both, move, "Retire", [self.asset], submit=False)
		self.assertRefused(as_user, both, api.approve, own.name, contains="another approver")

	def test_manager_may_approve_own(self):
		doc = as_user(MANAGER_USER, move, "Retire", [self.asset], submit=False)
		as_user(MANAGER_USER, api.approve, doc.name)
		doc.reload()
		as_user(MANAGER_USER, doc.submit)
		self.assertEqual(state(ASSET, self.asset)["status"], "Retired")

	def test_submit_refused_without_approval(self):
		doc = self.draft_as_clerk()
		self.assertRefused(as_user, CLERK_USER, doc.submit, contains="needs an Inventory Approver")
		self.assertEqual(state(ASSET, self.asset)["status"], "Needs check")

	def test_typed_approval_refused(self):
		doc = self.draft_as_clerk()
		self.assertRefused(as_user, CLERK_USER, frappe.client.set_value, "Inventory Movement", doc.name,
			"approved_by", APPROVER_USER, contains="Approve action")
		new = as_user(CLERK_USER, move, "Retire", [self.asset], submit=False, approved_by=APPROVER_USER,
			approved_at=frappe.utils.now_datetime())
		self.assertIsNone(new.approved_by)

	def test_editing_items_clears_approval(self):
		doc = self.draft_as_clerk()
		approve_as(doc.name)
		doc.reload()
		self.assertEqual(doc.approved_by, APPROVER_USER)
		doc.reason = "Old and slow"  # not the items: approval stays
		as_user(CLERK_USER, doc.save)
		self.assertEqual(frappe.db.get_value("Inventory Movement", doc.name, "approved_by"), APPROVER_USER)
		other = make_asset(category=category("Networking", "Asset", "RT")).name
		move("Fault found", [other])
		doc.reload()
		doc.append("items", {"item_type": ASSET, "item": other})
		as_user(CLERK_USER, doc.save)
		self.assertEqual(frappe.db.get_value("Inventory Movement", doc.name, ["approved_by", "approved_at"]),
			(None, None))
		self.assertRefused(as_user, CLERK_USER, doc.submit, contains="needs an Inventory Approver")

	def test_request_then_approve_from_notification(self):
		doc = self.draft_as_clerk()
		disabled = make_user("inv.oldapprover@example.com", "Inventory Approver")
		frappe.db.set_value("User", disabled, "enabled", 0)
		sent = as_user(CLERK_USER, api.request_approval, doc.name)
		self.assertIn(APPROVER_USER, sent)
		self.assertNotIn(disabled, sent)
		self.assertTrue(notifications(APPROVER_USER, doc.name))
		# the approver opens the movement from the notification and approves it
		self.assertTrue(frappe.has_permission("Inventory Movement", doc=doc.name, user=APPROVER_USER))
		self.assertFalse(frappe.has_permission("Inventory Movement", "write", doc=doc.name, user=APPROVER_USER))
		as_user(APPROVER_USER, api.approve, doc.name)
		doc.reload()
		as_user(CLERK_USER, doc.submit)
		self.assertEqual(state(ASSET, self.asset)["status"], "Retired")
		self.assertRefused(as_user, APPROVER_USER, api.approve, doc.name, contains="Only a draft")

	def test_only_approval_types_can_be_approved(self):
		doc = as_user(CLERK_USER, move, "Pass check", [self.asset], submit=False)
		self.assertRefused(as_user, APPROVER_USER, api.approve, doc.name, contains="does not need approval")


class TestAcknowledge(MovementCase):
	def test_only_recipient_once(self):
		doc = move("Issue", [make_asset().name], to_holder_type="Person", to_user=HOLDER)
		self.assertTrue(notifications(HOLDER, doc.name))
		self.assertRefused(as_user, OTHER, api.acknowledge, doc.name, contains=f"Only {HOLDER}")
		self.assertRefused(api.acknowledge, doc.name, contains=f"Only {HOLDER}")  # not even Administrator
		as_user(HOLDER, api.acknowledge, doc.name)
		doc.reload()
		self.assertEqual(doc.acknowledged_by, HOLDER)
		self.assertTrue(doc.acknowledged_at)
		self.assertRefused(as_user, HOLDER, api.acknowledge, doc.name, contains="Already acknowledged")

	def test_lines_notify_too_but_not_teams_drafts_or_stock(self):
		line = move("Issue line", [make_line("0772000201").name], to_holder_type="Person", to_user=HOLDER)
		self.assertTrue(notifications(HOLDER, line.name))
		as_user(HOLDER, api.acknowledge, line.name)

		team = move("Issue", [make_asset().name], to_holder_type="Team", to_team=make_team("_Test Inv Team K"))
		self.assertRefused(api.acknowledge, team.name, contains="Only a submitted issue")
		draft = move("Issue", [make_asset().name], submit=False, to_holder_type="Person", to_user=HOLDER)
		self.assertRefused(as_user, HOLDER, api.acknowledge, draft.name, contains="Only a submitted issue")
		item = bulk_item()
		move("Add stock", [{"item": item, "qty": 3}], to_location=self.store)
		bulk = move("Issue stock", [{"item": item, "qty": 1, "from_location": self.store}], to_user=HOLDER)
		self.assertFalse(notifications(HOLDER, bulk.name))
		self.assertRefused(as_user, HOLDER, api.acknowledge, bulk.name, contains="Only a submitted issue")

	def test_acknowledgement_cannot_be_typed(self):
		doc = move("Issue", [make_asset().name], to_holder_type="Person", to_user=HOLDER)
		doc.acknowledged_by = HOLDER
		self.assertRefused(doc.save, contains="Only the recipient")


class TestKit(MovementCase):
	def kit(self):
		name = "_Test Inv Kit"
		if not frappe.db.exists("Kit Template", name):
			frappe.get_doc({"doctype": "Kit Template", "kit_name": name, "lines": [
				{"category": phones(), "qty": 2}, {"category": laptops(), "qty": 1}]}).insert()
		return name

	def test_full_kit(self):
		phones_ = [make_asset(category=phones()).name for _ in range(2)]
		laptop = make_asset(category=laptops()).name
		result = api.make_kit_issue(HOLDER, self.kit())
		self.assertEqual(result["shortfalls"], [])
		doc = frappe.get_doc("Inventory Movement", result["movement"])
		self.assertEqual((doc.docstatus, doc.movement_type, doc.to_user), (0, "Issue", HOLDER))
		self.assertEqual(sorted(r.item for r in doc.items), sorted(phones_ + [laptop]))
		self.assertEqual(state(ASSET, laptop)["status"], "In store")  # a draft changes nothing

	def test_shortfalls_name_the_drafts(self):
		make_asset(category=phones())
		first = api.make_kit_issue(HOLDER, self.kit())
		self.assertEqual({s["category"] for s in first["shortfalls"]}, {phones(), laptops()})
		second = api.make_kit_issue(OTHER, self.kit())
		self.assertIsNone(second["movement"])
		phone_gap = next(s for s in second["shortfalls"] if s["category"] == phones())
		self.assertEqual((phone_gap["needed"], phone_gap["found"]), (2, 0))
		self.assertIn(first["movement"], phone_gap["message"])
		# other drafts already on the site may hold phones too
		self.assertIn(first["movement"], [h["movement"] for h in phone_gap["on_drafts"]])

	def test_bulk_kit_lines_are_reported(self):
		kit = frappe.get_doc({"doctype": "Kit Template", "kit_name": "_Test Inv Bulk Kit", "lines": [
			{"category": category("_Test Inv Bulk", "Bulk"), "qty": 2}]}).insert()
		result = api.make_kit_issue(HOLDER, kit.name)
		self.assertIsNone(result["movement"])
		self.assertIn("issued separately as stock", result["shortfalls"][0]["message"])

	def test_only_staff_make_kits(self):
		self.assertRefused(as_user, HOLDER, api.make_kit_issue, HOLDER, self.kit(), contains="Clerk or Manager")


class TestUserDisable(MovementCase):
	def disable(self, user):
		doc = frappe.get_doc("User", user)
		doc.enabled = 0
		doc.save(ignore_permissions=True)

	def test_blocked_while_holding(self):
		asset = self.issued()
		line = move("Issue line", [make_line("0772000211").name], to_holder_type="Person", to_user=HOLDER).items[0].item
		item = bulk_item()
		move("Add stock", [{"item": item, "qty": 3}], to_location=self.store)
		move("Issue stock", [{"item": item, "qty": 2, "from_location": self.store}], to_user=HOLDER)
		err = self.assertRefused(self.disable, HOLDER, contains="still holds")
		for thing in (asset, line, f"{item} × 2"):
			self.assertIn(thing, str(err))
		move("Return", [{"item": asset, "condition": "Good"}], to_location=self.store)
		move("Return line", [line])
		move("Return stock", [{"item": item, "qty": 2}], to_user=HOLDER, to_location=self.store)
		self.disable(HOLDER)
		self.assertEqual(frappe.db.get_value("User", HOLDER, "enabled"), 0)

	def test_lost_items_do_not_block(self):
		asset = self.issued()
		move("Report lost", [asset])
		self.disable(HOLDER)


class TestMovementPermissions(MovementCase):
	def setUp(self):
		super().setUp()
		make_user(CLERK_USER, "Inventory Clerk")
		make_user(APPROVER_USER, "Inventory Approver")
		make_user(LEAD, "Inventory Team Lead")
		self.team = make_team("_Test Inv Team P", lead=LEAD)

	def test_normal_user_cannot_issue(self):
		asset = make_asset().name
		self.assertRefused(as_user, HOLDER, move, "Issue", [asset], to_holder_type="Person", to_user=HOLDER,
			contains="only record")
		mine = self.issued()
		self.assertRefused(as_user, HOLDER, move, "Return", [{"item": mine, "condition": "Good"}],
			to_location=self.store, contains="only record")

	def test_normal_user_reports_lost_and_takes_out_own_items(self):
		mine, theirs = self.issued(), make_asset().name
		move("Issue", [theirs], to_holder_type="Person", to_user=OTHER)
		as_user(HOLDER, move, "Take out", [mine])
		self.assertEqual(state(ASSET, mine)["out_overnight"], 1)
		self.assertRefused(as_user, HOLDER, move, "Take out", [theirs], contains="not held by you")
		as_user(HOLDER, move, "Report lost", [mine])
		self.assertEqual(state(ASSET, mine)["status"], "Lost or stolen")

	def test_normal_user_reports_own_line_lost(self):
		mine = move("Issue line", [make_line("0772000221").name], to_holder_type="Person", to_user=HOLDER).items[0].item
		theirs = move("Issue line", [make_line("0772000222").name], to_holder_type="Person", to_user=OTHER).items[0].item
		self.assertRefused(as_user, HOLDER, move, "Report line lost", [theirs], contains="not held by you")
		self.assertRefused(as_user, HOLDER, move, "Mark off", [mine], contains="only record")
		as_user(HOLDER, move, "Report line lost", [mine])
		self.assertEqual(state(LINE, mine)["status"], "Lost")

	def test_only_manager_cancels(self):
		make_user(MANAGER_USER, "Inventory Manager")
		doc = as_user(CLERK_USER, move, "Issue", [make_asset().name], to_holder_type="Person", to_user=HOLDER)
		self.assertRefused(as_user, CLERK_USER, doc.cancel)
		doc.reload()
		as_user(MANAGER_USER, doc.cancel)

	def test_who_reads_which_movements(self):
		ours = move("Issue", [make_asset().name], to_holder_type="Team", to_team=self.team)
		mine = move("Issue", [make_asset().name], to_holder_type="Person", to_user=HOLDER)
		theirs = move("Issue", [make_asset().name], to_holder_type="Person", to_user=OTHER)
		visible = lambda user: set(as_user(user, frappe.get_list, "Inventory Movement", pluck="name"))
		self.assertTrue({ours.name}.issubset(visible(LEAD)))
		self.assertTrue(visible(LEAD).isdisjoint({mine.name, theirs.name}))
		self.assertEqual(visible(HOLDER) & {ours.name, mine.name, theirs.name}, {mine.name})
		self.assertTrue({ours.name, mine.name, theirs.name} <= visible(APPROVER_USER))
		self.assertTrue({ours.name, mine.name, theirs.name} <= visible(CLERK_USER))
		self.assertFalse(frappe.has_permission("Inventory Movement", doc=theirs.name, user=HOLDER))
		self.assertFalse(frappe.has_permission("Inventory Movement", "cancel", doc=mine.name, user=HOLDER))
		self.assertFalse(frappe.has_permission("Inventory Movement", "cancel", doc=mine.name, user=CLERK_USER))
		self.assertFalse(frappe.has_permission("Inventory Movement", "export", user=CLERK_USER))


class TestConcurrency(InventoryTestCase):
	"""Two people submit a movement on the same asset at the same moment: exactly one wins."""

	def setUp(self):
		super().setUp()
		cat = category("Networking", "Asset", "RT")
		self.series = frappe.db.sql("select name, current from tabSeries where name like 'VTX-RT-' or name like 'MOV-%%'")
		self.asset = make_asset(category=cat).name
		self.first = move("Fault found", [self.asset], submit=False).name
		self.second = move("Fault found", [self.asset], submit=False).name
		frappe.db.commit()  # both connections must see the asset and the drafts

	def tearDown(self):
		# Frappe's secondary_connection() leaves frappe.local.db on the secondary connection after
		# its first use: release it and get back to the primary before cleaning up
		if self._secondary_connection:
			self._secondary_connection.rollback()
		frappe.local.db = self._primary_connection
		frappe.db.rollback()
		names = (self.first, self.second)
		frappe.db.delete("Inventory Movement Item", {"parent": ("in", names)})
		frappe.db.delete("Inventory Movement", {"name": ("in", names)})
		frappe.db.delete("Inventory Asset", {"name": self.asset})
		frappe.db.delete("Version", {"docname": ("in", (*names, self.asset))})
		# put the number series back where they were, so the test leaves no gap in real numbering
		frappe.db.sql("delete from tabSeries where name like 'VTX-RT-' or name like 'MOV-%%'")
		for name, current in self.series:
			frappe.db.sql("insert into tabSeries (name, current) values (%s, %s)", (name, current))
		frappe.db.commit()
		super().tearDown()

	def test_one_of_two_simultaneous_submits_wins(self):
		with self.primary_connection():
			frappe.get_doc("Inventory Movement", self.first).submit()  # holds the asset's row lock
		with self.secondary_connection():
			frappe.db.sql("set session innodb_lock_wait_timeout = 1")
			with self.assertRaises(frappe.QueryTimeoutError):  # waits on the lock, gives up
				frappe.get_doc("Inventory Movement", self.second).submit()
			frappe.db.rollback()
		with self.primary_connection():
			frappe.db.commit()
		with self.secondary_connection():
			with self.assertRaises(MovementError) as ctx:  # sees the first one's result
				frappe.get_doc("Inventory Movement", self.second).submit()
			self.assertIn("is Needs check. Fault found needs it to be In store", str(ctx.exception))
			frappe.db.rollback()
		with self.primary_connection():
			self.assertEqual(frappe.db.get_value("Inventory Movement", self.first, "docstatus"), 1)
			self.assertEqual(frappe.db.get_value("Inventory Movement", self.second, "docstatus"), 0)
			self.assertEqual(frappe.db.get_value("Inventory Asset", self.asset, "status"), "Needs check")
