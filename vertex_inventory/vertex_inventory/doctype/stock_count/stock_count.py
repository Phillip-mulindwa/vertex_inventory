# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""IT's physical count. create_count() fills the expected rows, scan() ticks them off (or adds an
Unexpected row). A count never changes records: on submit it raises DRAFT movements and IT
to-dos, all linked back to the count."""

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime

from vertex_inventory import weekly
from vertex_inventory.movement_engine import is_staff
from vertex_inventory.movement_rules import ASSET, LINE, LINE_DEAD

NOTE_NEEDED = ("Missing", "Problem")
FLAG = "inventory_stock_count_system"  # create_count / scan are filling rows
SYSTEM_ROW_FIELDS = ("item_type", "item", "expected", "expected_holder", "scanned_at", "scanned_by")


class StockCount(Document):
	def validate(self):
		self.guard_rows()
		for row in self.rows:
			row.result = result_of(row)

	def guard_rows(self):
		"""Only create_count / scan say what was expected and who scanned it; by hand a row is Unexpected."""
		if frappe.flags.get(FLAG):
			return
		before = {} if self.is_new() else {r.name: r for r in (self.get_doc_before_save() or frappe.get_doc(
			self.doctype, self.name)).rows}
		for row in self.rows:
			if old := before.get(row.name):
				for field in SYSTEM_ROW_FIELDS:
					row.set(field, old.get(field))
			else:  # a row added by hand
				row.expected, row.scanned_at, row.scanned_by = 0, None, None
				row.expected_holder = frappe.db.get_value(row.item_type, row.item, "holder") if row.item_type and row.item \
					else None

	def before_submit(self):
		if gaps := [str(r.idx) for r in self.rows if r.result in NOTE_NEEDED and not (r.note or "").strip()]:
			frappe.throw(_("Add a note to every Missing or Problem row (rows {0}).").format(", ".join(gaps)),
				title=_("Notes needed"))
		self.counted_by = frappe.session.user

	def on_submit(self):
		for row in self.rows:
			why = _("Stock count {0}").format(self.name)
			if row.result == "Missing":
				weekly.raise_lost(row.item_type, row.item, self, _("{0}: not found. {1}").format(why, row.note))
			elif row.result == "Problem":
				if row.item_type == ASSET and frappe.db.get_value(ASSET, row.item, "status") == "In store":
					weekly.draft_movement("Fault found", ASSET, row.item, self, _("{0}: {1}").format(why, row.note))
				else:
					weekly.it_todo(_("{0}: problem with {1}. {2}").format(why, row.item, row.note), row.item_type, row.item)
			elif row.result == "Unexpected":
				weekly.it_todo(_("{0}: {1} was found but not expected here. {2}").format(why, row.item, row.note or ""),
					row.item_type, row.item)


def result_of(row) -> str:
	if not row.expected:
		return "Unexpected"
	if not row.found:
		return "Missing"
	if row.result == "Problem" or row.condition == "Damaged" or (row.item_type == LINE and not (
			row.sim_where_recorded and row.whatsapp_running)):
		return "Problem"
	return "Found"


def expected_items(count_type: str, team: str | None, location: str | None, week) -> list[tuple[str, str, str]]:
	"""(item_type, item, holder) rows a new count expects to find."""
	live_assets = {"status": ["not in", weekly.ASSET_DEAD]}
	live_lines = {"status": ["not in", LINE_DEAD]}
	if count_type == "Weekly spot":
		if not team:
			frappe.throw(_("A weekly spot count is per team: choose the team."))
		pool = frappe.get_all(ASSET, filters={"team": team, "status": "Issued"}, pluck="name", order_by="name")
		last = frappe.get_all("Stock Count", filters={"count_type": "Weekly spot", "team": team,
			"week_start": weekly.week_start(week) - weekly.timedelta(days=7), "docstatus": ["<", 2]}, pluck="name")
		avoid = frappe.get_all("Stock Count Row", filters={"parent": ["in", last or [""]], "parenttype": "Stock Count"},
			pluck="item")
		chosen = weekly.pick(pool, int(weekly.settings().spot_checks_per_team or 0), avoid)
		return [(ASSET, n, frappe.db.get_value(ASSET, n, "holder")) for n in sorted(chosen)]
	rows = []
	if count_type in ("Monthly team", "Quarterly full"):
		filters = dict(live_assets)
		if team:
			filters["team"] = team
		elif count_type == "Monthly team":
			frappe.throw(_("A monthly team count needs the team."))
		if location:
			filters["location"] = location
		rows += [(ASSET, a.name, a.holder) for a in frappe.get_all(ASSET, filters=filters, fields=["name", "holder"],
			order_by="name")]
	if count_type in ("Monthly team", "Quarterly full", "Line check") and not (location and count_type != "Line check"):
		filters = dict(live_lines)
		if team:
			filters["team"] = team
		rows += [(LINE, l.name, l.holder) for l in frappe.get_all(LINE, filters=filters, fields=["name", "holder"],
			order_by="name")]
	return rows


def make_count(count_type: str, team: str | None = None, location: str | None = None) -> "StockCount":
	week = weekly.week_start(now_datetime().date())
	doc = frappe.get_doc({
		"doctype": "Stock Count", "count_type": count_type, "team": team, "location": location, "week_start": week,
		"rows": [{"item_type": t, "item": n, "expected_holder": h, "expected": 1}
			for t, n, h in expected_items(count_type, team, location, week)],
	})
	frappe.flags[FLAG] = True
	try:
		doc.insert(ignore_permissions=True)
	finally:
		frappe.flags[FLAG] = False
	return doc


def _staff_only():
	if not is_staff():
		frappe.throw(_("Only an Inventory Clerk or Manager can count stock."), frappe.PermissionError)


@frappe.whitelist()
def create_count(count_type: str, team: str | None = None, location: str | None = None):
	_staff_only()
	return make_count(count_type, team, location).name


def find_item(code: str) -> tuple[str, str] | None:
	"""An asset tag, IMEI or serial, or a line number, to (item_type, item)."""
	code = (code or "").strip()
	if not code:
		return None
	if frappe.db.exists(ASSET, code.upper()):
		return ASSET, code.upper()
	if asset := frappe.get_all(ASSET, or_filters={"imei_1": code, "imei_2": code, "serial_no": code}, pluck="name",
			limit=1):
		return ASSET, asset[0]
	if asset := frappe.db.get_value(ASSET, {"label": code}):
		return ASSET, asset
	from vertex_inventory.validators import number_candidates

	# no network is known for a typed number: try the default country, then Uganda and the UK
	for number in number_candidates(code):
		if frappe.db.exists(LINE, number):
			return LINE, number
	return None


@frappe.whitelist()
def scan(count: str, code: str):
	_staff_only()
	doc = frappe.get_doc("Stock Count", count)
	if doc.docstatus != 0:
		frappe.throw(_("This count is already submitted."))
	found = find_item(code)
	if not found:
		frappe.throw(_("Nothing matches {0}.").format(code), title=_("Not found"))
	item_type, item = found
	row = next((r for r in doc.rows if r.item_type == item_type and r.item == item), None)
	if row and row.found:
		return {"row": row.idx, "item": item, "result": row.result, "already": True}
	if not row:
		row = doc.append("rows", {"item_type": item_type, "item": item, "expected": 0,
			"expected_holder": frappe.db.get_value(item_type, item, "holder")})
	row.found, row.scanned_at, row.scanned_by = 1, now_datetime(), frappe.session.user
	if item_type == LINE:
		row.sim_where_recorded = row.whatsapp_running = 1  # assumed fine; untick what is not
	frappe.flags[FLAG] = True
	try:
		doc.save(ignore_permissions=True)
	finally:
		frappe.flags[FLAG] = False
	return {"row": row.idx, "item": item, "result": row.result, "already": False}
