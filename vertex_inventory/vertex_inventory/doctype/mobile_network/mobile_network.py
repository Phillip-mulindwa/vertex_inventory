# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

from frappe.model.document import Document


class MobileNetwork(Document):
	"""A mobile network (EE, MTN…): its country decides how local numbers are written and what a lost
	SIM needs; its inactivity days decide when a line on it is marked at risk."""
	pass
