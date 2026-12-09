# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from vertex_inventory import costs
from vertex_inventory.custody import guard, guard_purchase_fields
from vertex_inventory.validators import clean, looks_like_id_number, normalise_number
from vertex_inventory.vertex_inventory.doctype.inventory_settings.inventory_settings import SettingsCurrency, default_currency

CUSTODY_FIELDS = (
	"status", "holder_type", "holder", "team", "location_kind", "in_device", "in_slot",
	"last_top_up", "last_checked_working", "blocked_on", "blocked_reason",
)
# custody (holder_type/holder) and network status are separate on a line: a new line is Off,
# in the store, loose
NEW_LINE = {
	"status": "Off", "holder_type": "Store", "holder": None, "team": None,
	"location_kind": "Loose", "in_device": None, "in_slot": None,
}


class PhoneLine(SettingsCurrency, Document):
	def autoname(self):
		self.number = normalise_number(self.number, self.network)
		self.name = self.number

	def validate(self):
		guard(self, CUSTODY_FIELDS, NEW_LINE)
		self.number = normalise_number(self.number, self.network)
		if self.is_new() and frappe.db.exists("Phone Line", self.number):
			frappe.throw(_("Line {0} already exists.").format(self.number), frappe.UniqueValidationError,
				title=_("Duplicate number"))
		if not self.currency:
			self.currency = default_currency()
		guard_purchase_fields(self, ("purchase", "purchase_price"))
		self.ugx_currency = "UGX"
		self.total_cost_ugx = costs.line_total(self)
		self.iccid = clean(self.iccid)
		if self.iccid:
			self.iccid = self.iccid.replace(" ", "")
			if dup := frappe.db.get_value("Phone Line", {"iccid": self.iccid, "name": ["!=", self.name or ""]}):
				frappe.throw(_("ICCID {0} is already on line {1}.").format(self.iccid, dup), frappe.UniqueValidationError,
					title=_("Duplicate ICCID"))
		self.registered_under = clean(self.registered_under)
		if looks_like_id_number(self.registered_under):
			frappe.throw(_("Registered under takes the company's or person's name only, never an ID number."),
				title=_("Name only"))
