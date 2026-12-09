# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Install safety: single DocTypes carry no Link defaults (Frappe's init_singles validates them before
after_install runs), and the setup plus every patch run cleanly on a half-installed site."""

import glob
import importlib
import json
import os

import frappe
from frappe.tests.utils import FrappeTestCase

from vertex_inventory import install

APP = os.path.dirname(os.path.dirname(__file__))


class TestInstall(FrappeTestCase):
	def test_no_link_defaults_on_singles(self):
		for path in glob.glob(os.path.join(APP, "vertex_inventory", "doctype", "*", "*.json")):
			meta = json.load(open(path))
			if not meta.get("issingle"):
				continue
			for f in meta["fields"]:
				with self.subTest(doctype=meta["name"], field=f["fieldname"]):
					self.assertFalse(f["fieldtype"] in ("Link", "Dynamic Link") and f.get("default"))

	def test_patches_rebuild_a_half_installed_site(self):
		"""Live: the app is recorded as installed but after_install never ran. Every patch, in order,
		must recreate the starting data. (Rolled back with the test.)"""
		frappe.db.sql("delete from `tabSingles` where doctype = 'Inventory Settings'")
		for name, _country in install.NETWORKS:
			if not frappe.db.exists("Phone Line", {"network": name}):
				frappe.db.delete("Mobile Network", name)
		frappe.db.set_value("Inventory Category", "Phones", "requires_data_wipe", 0)
		lines = open(os.path.join(APP, "patches.txt")).read().split("[post_model_sync]")[1].split("\n")
		patches = [l.strip() for l in lines if l.strip() and not l.strip().startswith("#")]
		self.assertEqual(patches[-1], "vertex_inventory.patches.v0_1.ensure_inventory_setup")
		for patch in patches:
			importlib.import_module(patch).execute()
		s = frappe.get_single("Inventory Settings")
		self.assertEqual((s.default_office_location, s.default_currency, s.alerts_to_role, s.weekly_check_day),
			("Kampala office", "UGX", "Inventory Manager", "Friday"))
		self.assertTrue(all(frappe.db.exists("Mobile Network", n) for n, _c in install.NETWORKS))
		self.assertEqual(frappe.db.get_value("Inventory Category", "Phones", "requires_data_wipe"), 1)
		for role in ("Inventory Manager", "Inventory Approver", "Inventory Clerk", "Inventory Team Lead"):
			self.assertTrue(frappe.db.exists("Role", role))
		install.ensure_inventory_setup()  # twice is harmless
		frappe.clear_cache(doctype="Inventory Settings")
