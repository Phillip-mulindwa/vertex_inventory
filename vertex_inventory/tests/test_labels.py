# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Asset stickers: QR to the asset URL, the PDF sheet, the print format, and who may print."""

import frappe

from vertex_inventory import labels
from vertex_inventory.tests.test_finance import as_user
from vertex_inventory.tests.test_movements import HOLDER, MovementCase
from vertex_inventory.tests.utils import CLERK_USER, make_asset, make_user


class TestLabels(MovementCase):
	def setUp(self):
		super().setUp()
		make_user(CLERK_USER, "Inventory Clerk")
		make_user(HOLDER)

	def test_qr_points_at_the_asset(self):
		name = make_asset().name
		self.assertTrue(labels.asset_url(name).endswith(f"/app/inventory-asset/{name}"))
		self.assertTrue(labels.asset_qr(name).startswith("data:image/png;base64,"))

	def test_sheet_pdf_for_selected_assets(self):
		names = [make_asset(model=f"Model {i}").name for i in range(4)]
		html = labels.sheet_html(names)
		self.assertEqual(html.count('class="sticker"'), 4)
		self.assertIn("Model 2", html)
		frappe.local.response = frappe._dict()
		as_user(CLERK_USER, labels.label_sheet, frappe.as_json(names))
		self.assertEqual(frappe.local.response.type, "pdf")
		self.assertTrue(frappe.local.response.filecontent.startswith(b"%PDF"))

	def test_sheet_for_a_purchase(self):
		from vertex_inventory.tests.test_finance import BIG, phone_units, phones_line, purchase, settings

		settings(purchase_approval_threshold=BIG, receipt_required_above=BIG)
		doc = purchase([phones_line(qty=2)], phone_units(901, 902))
		bought = frappe.get_all("Inventory Asset", filters={"purchase": doc.name}, pluck="name", order_by="name")
		self.assertEqual(len(bought), 2)
		self.assertEqual(labels.names_for(purchase=doc.name), bought)
		self.assertEqual(labels.names_for(names=",".join(bought)), bought)
		frappe.local.response = frappe._dict()
		as_user(CLERK_USER, labels.label_sheet, purchase=doc.name)
		self.assertTrue(frappe.local.response.filecontent.startswith(b"%PDF"))

	def test_only_it_prints_labels(self):
		name = make_asset().name
		self.assertRefused(as_user, HOLDER, labels.label_sheet, name)
		self.assertRefused(as_user, CLERK_USER, labels.label_sheet, "[]")

	def test_print_format_renders_the_qr(self):
		name = make_asset().name
		html = frappe.get_print("Inventory Asset", name, print_format="Asset Label")
		self.assertIn("data:image/png;base64,", html)
		self.assertIn(name, html)
