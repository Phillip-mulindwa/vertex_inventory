# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.model.naming import make_autoname

from vertex_inventory import costs
from vertex_inventory.custody import guard, guard_purchase_fields
from vertex_inventory.validators import check_imei, clean
from vertex_inventory.vertex_inventory.doctype.inventory_settings.inventory_settings import SettingsCurrency, default_currency

BYOD = "Personal (BYOD)"
CUSTODY_FIELDS = ("status", "holder_type", "holder", "team", "location", "out_overnight", "out_since",
	"out_overdue")
NEW_ASSET = {"status": "In store", "holder_type": "Store", "holder": None}


class InventoryAsset(SettingsCurrency, Document):
	def autoname(self):
		# make_autoname from the controller (not meta.autoname) so deleting the latest asset never
		# hands its number out again
		if self.ownership == BYOD:
			self.name = make_autoname("BYOD-.####", doc=self)
			return
		prefix = self.category and frappe.db.get_value("Inventory Category", self.category, "tag_prefix")
		if not prefix:
			frappe.throw(_("Choose an Asset category with a tag prefix before saving."), title=_("No tag prefix"))
		self.name = make_autoname(f"VTX-{prefix}-.####", doc=self)

	def onload(self):
		self.set_onload("activated_numbers", activated_numbers(self.name))

	def validate(self):
		guard(self, CUSTODY_FIELDS, NEW_ASSET)
		self.check_category()
		self.check_ownership()
		self.check_identifiers()
		if self.is_new() and not self.sim_slots and self.category:
			self.sim_slots = frappe.db.get_value("Inventory Category", self.category, "default_sim_slots") or 0
		if not self.currency:
			self.currency = default_currency()
		guard_purchase_fields(self, ("purchase",))
		# count-day stock is told apart from purchased stock without anyone ticking a box
		self.opening_stock = 1 if self.ownership == "Company" and not self.purchase else 0
		self.ugx_currency = "UGX"
		self.total_cost_ugx = costs.asset_total(self)

	def check_category(self):
		if frappe.db.get_value("Inventory Category", self.category, "tracking") != "Asset":
			frappe.throw(_("{0} is a Bulk category. Choose an Asset category.").format(self.category))

	def check_ownership(self):
		if self.ownership == BYOD:
			self.byod_owner_name = clean(self.byod_owner_name)
			if not self.byod_owner_name:
				frappe.throw(_("Enter the BYOD owner's name."), title=_("Owner missing"))

	def check_identifiers(self):
		for field in ("serial_no", "imei_1", "imei_2", "label"):
			self.set(field, clean(self.get(field)))
		if self.label and (dup := frappe.db.get_value("Inventory Asset", {"label": self.label, "name": ["!=", self.name or ""]})):
			frappe.throw(_("Label {0} is already on {1}.").format(self.label, dup), frappe.UniqueValidationError,
				title=_("Duplicate label"))
		check_imei(self.imei_1, _("IMEI 1"))
		check_imei(self.imei_2, _("IMEI 2"))
		if self.imei_1 and self.imei_1 == self.imei_2:
			frappe.throw(_("IMEI 1 and IMEI 2 cannot be the same."), title=_("Duplicate IMEI"))

		other = ["!=", self.name or ""]
		if self.serial_no and (dup := frappe.db.get_value(
			"Inventory Asset", {"serial_no": self.serial_no, "name": other}
		)):
			frappe.throw(_("Serial no {0} is already on {1}.").format(self.serial_no, dup), frappe.UniqueValidationError,
				title=_("Duplicate serial no"))
		for imei in (self.imei_1, self.imei_2):
			if imei and (dup := frappe.get_all(
				"Inventory Asset", filters={"name": other}, or_filters={"imei_1": imei, "imei_2": imei},
				pluck="name", limit=1,
			)):
				frappe.throw(_("IMEI {0} is already on {1}.").format(imei, dup[0]), frappe.UniqueValidationError,
					title=_("Duplicate IMEI"))


def activated_numbers(asset: str) -> list[dict]:
	"""Line Accounts activated using this phone, with where each number's SIM is now (for the form)."""
	accounts = frappe.get_all("Line Account", filters={"activated_using_device": asset},
		fields=["name", "line", "app", "status", "running_on"], order_by="line, app")
	lines = {l.name: l for l in frappe.get_all("Phone Line", filters={"name": ["in", [a.line for a in accounts] or [""]]},
		fields=["name", "location_kind", "in_device", "in_slot", "holder_type", "holder", "team", "status"])}
	for a in accounts:
		line = lines.get(a.line) or frappe._dict()
		if line.location_kind == "In phone" and line.in_device:
			a.sim_now = _("In {0}, {1}").format(line.in_device, _(line.in_slot or ""))
		else:
			who = line.holder if line.holder_type == "Person" else (line.team if line.holder_type == "Team" else _("store"))
			a.sim_now = _("Loose, with {0}").format(who or _("store"))
		a.line_status = line.status
	return accounts
