# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import re

import frappe
from frappe import _
from frappe.utils.nestedset import NestedSet

from vertex_inventory.validators import clean


class InventoryCategory(NestedSet):
	nsm_parent_field = "parent_inventory_category"

	def validate(self):
		self.category_name = (self.category_name or "").strip()
		self.tag_prefix = clean(self.tag_prefix)
		if self.tag_prefix:
			self.tag_prefix = self.tag_prefix.upper()
		if self.tracking == "Asset":
			if not self.tag_prefix:
				frappe.throw(_("A tag prefix is required for an Asset category."), title=_("Tag prefix missing"))
			if not re.fullmatch(r"[A-Z]{2,3}", self.tag_prefix):
				frappe.throw(_("The tag prefix must be 2 or 3 capital letters, e.g. PH."), title=_("Invalid tag prefix"))
		elif self.tag_prefix:
			self.tag_prefix = None  # Bulk items are counted, never tagged
		if self.tag_prefix and frappe.db.exists(
			"Inventory Category", {"tag_prefix": self.tag_prefix, "name": ["!=", self.name]}
		):
			frappe.throw(_("Tag prefix {0} is already used by another category.").format(self.tag_prefix))
		for row in self.spec_fields:
			if row.fieldtype == "Select" and not (row.options or "").strip():
				frappe.throw(_("Spec field {0} is a Select: give its options.").format(row.label))
