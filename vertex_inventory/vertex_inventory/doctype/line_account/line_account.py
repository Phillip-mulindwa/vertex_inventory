# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

import frappe
from frappe import _
from frappe.model.document import Document

from vertex_inventory.validators import clean


class LineAccount(Document):
	def validate(self):
		self.activated_using_person = clean(self.activated_using_person)
		if not self.activated_using_person:
			frappe.throw(_("Enter the person whose details activated this account."))
		if self.status == "Running" and (other := frappe.db.get_value(
			"Line Account",
			{"line": self.line, "app": self.app, "status": "Running", "name": ["!=", self.name or ""]},
		)):
			frappe.throw(
				_("Line {0} already has a Running {1} account ({2}). Mark that one logged out first.").format(
					self.line, self.app, other),
				title=_("Already running"),
			)
