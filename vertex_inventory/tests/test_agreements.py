# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Device agreements: a warning on handover without one, a block when the settings say so."""

import frappe
from frappe.utils import add_days, today

from vertex_inventory.tests.test_movements import HOLDER, OTHER, MovementCase
from vertex_inventory.tests.utils import make_asset, make_line, make_user, move, state


def agree(user, version=None, signed_on=None):
	return frappe.get_doc({"doctype": "Device Agreement", "user": user, "signed_on": signed_on or today(),
		"version": version, "agreement_file": "/files/agreement.pdf"}).insert()


class TestDeviceAgreement(MovementCase):
	def setUp(self):
		super().setUp()
		make_user(HOLDER)
		make_user(OTHER)
		frappe.db.set_single_value("Inventory Settings", {"require_device_agreement": 0, "current_agreement_version": None})
		frappe.clear_messages()

	def warned(self):
		return any("device agreement" in str(m).lower() for m in frappe.message_log)

	def test_warns_but_issues_without_an_agreement(self):
		asset = make_asset().name
		move("Issue", [asset], to_holder_type="Person", to_user=HOLDER)
		self.assertTrue(self.warned())
		self.assertEqual(state("Inventory Asset", asset)["holder"], HOLDER)

	def test_no_warning_with_an_agreement(self):
		agree(HOLDER)
		move("Issue", [make_asset().name], to_holder_type="Person", to_user=HOLDER)
		self.assertFalse(self.warned())

	def test_setting_makes_it_a_block_for_every_handover(self):
		frappe.db.set_single_value("Inventory Settings", "require_device_agreement", 1)
		asset, line = make_asset().name, make_line("0772800101").name
		self.assertRefused(move, "Issue", [asset], to_holder_type="Person", to_user=HOLDER, contains="agreement")
		self.assertRefused(move, "Issue line", [line], to_holder_type="Person", to_user=HOLDER, contains="agreement")
		agree(HOLDER)
		move("Issue", [asset], to_holder_type="Person", to_user=HOLDER)
		self.assertRefused(move, "Transfer", [asset], to_holder_type="Person", to_user=OTHER, contains="agreement")

	def test_current_version_only_when_set(self):
		agree(HOLDER, version="2025-1")
		frappe.db.set_single_value("Inventory Settings", {"require_device_agreement": 1,
			"current_agreement_version": "2026-1"})
		self.assertRefused(move, "Issue", [make_asset().name], to_holder_type="Person", to_user=HOLDER)
		agree(HOLDER, version="2026-1")
		move("Issue", [make_asset().name], to_holder_type="Person", to_user=HOLDER)

	def test_team_handovers_and_store_returns_are_not_checked(self):
		frappe.db.set_single_value("Inventory Settings", "require_device_agreement", 1)
		team = frappe.get_doc({"doctype": "Team", "team_name": "_Test Inv Agreement Team", "active": 1}).insert(
			ignore_permissions=True).name
		move("Issue", [make_asset().name], to_holder_type="Team", to_team=team)

	def test_no_future_signing_date(self):
		self.assertRefused(agree, HOLDER, signed_on=add_days(today(), 3))
