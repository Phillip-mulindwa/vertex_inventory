# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""The handover slip: one printable page for a person receiving devices (an Issue / Transfer, or
everything they hold now): the Vertex logo, who, the items by label, the numbers on each phone,
the date, a QR to the record and two signature lines."""

import base64
import os
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import escape_html, get_url, now_datetime
from frappe.utils.pdf import get_pdf

from vertex_inventory.devices import Picture, format_number, scope
from vertex_inventory.labels import qr_data_uri
from vertex_inventory.movement_engine import is_staff
from vertex_inventory.movement_rules import ASSET, LINE

STYLE = """<style>
	@page { size: A4; margin: 16mm 16mm 14mm; }
	body { font-family: Helvetica, Arial, sans-serif; color: #0f1f17; font-size: 11pt; }
	.head { display: table; width: 100%; border-bottom: 2px solid #266649; padding-bottom: 6mm; margin-bottom: 6mm; }
	.head > div { display: table-cell; vertical-align: middle; }
	.head .logo img { height: 14mm; }
	.head .qr { text-align: right; width: 32mm; }
	.head .qr img { width: 28mm; height: 28mm; }
	h1 { font-size: 20pt; font-weight: normal; margin: 0 0 2mm; }
	.muted { color: #5f6d64; }
	table.items { width: 100%; border-collapse: collapse; margin-top: 4mm; }
	table.items th { text-align: left; font-size: 9pt; color: #5f6d64; text-transform: uppercase; letter-spacing: 0.5pt;
		border-bottom: 1px solid #c9d3cc; padding: 2mm 1mm; }
	table.items td { border-bottom: 1px solid #e3e8e3; padding: 3mm 1mm; vertical-align: top; }
	.title { font-weight: bold; font-size: 12pt; }
	.tag { color: #5f6d64; font-size: 8.5pt; }
	.num { font-size: 10.5pt; }
	.sign { margin-top: 18mm; display: table; width: 100%; }
	.sign > div { display: table-cell; width: 50%; padding-right: 10mm; }
	.line { border-top: 1px solid #0f1f17; margin-top: 16mm; padding-top: 2mm; font-size: 9.5pt; color: #5f6d64; }
	.foot { margin-top: 10mm; font-size: 9pt; color: #5f6d64; }
</style>"""


def _logo() -> str:
	path = os.path.join(os.path.dirname(__file__), "public", "images", "vertex-logo-horizontal.png")
	with open(path, "rb") as f:
		return "data:image/png;base64," + base64.b64encode(f.read()).decode()


def slip_html(user: str, movement: str | None = None) -> str:
	p = Picture()
	if movement:
		mov = frappe.get_doc("Inventory Movement", movement)
		assets = [r.item for r in mov.items if r.item_type == ASSET]
		lines = [r.item for r in mov.items if r.item_type == LINE]
		day = mov.posting_datetime
		url = get_url(f"/app/inventory-movement/{quote(mov.name)}")
		title = _("Handover slip")
	else:
		assets = [a.name for a in p.assets.values() if a.holder_type == "Person" and a.holder == user
			and a.ownership != "Personal (BYOD)"]
		lines = []
		day = now_datetime()
		url = get_url(f"/app/devices?person={quote(user)}")
		title = _("Devices held")
	rows = []
	shown = set()
	for name in assets:
		a = p.assets.get(name)
		if not a:
			continue
		numbers = [n for n, l in p.lines.items() if p.used_on(l) == name]
		shown.update(numbers)
		nums = "<br>".join(f'<span class="num">{escape_html(format_number(n))}</span>'
			+ (f' <span class="muted">· {escape_html(", ".join(a2.app for a2 in p.running(n)))}</span>' if p.running(n) else "")
			for n in numbers) or '<span class="muted">—</span>'
		rows.append(f'<tr><td><div class="title">{escape_html(p.base(a))}</div><div class="tag">{escape_html(a.name)}</div></td>'
			f'<td>{escape_html(" ".join(x for x in (a.make, a.model) if x) or a.category or "")}</td>'
			f'<td>{escape_html(_(a.condition or ""))}</td><td>{nums}</td></tr>')
	for n in lines:
		if n in shown:
			continue
		rows.append(f'<tr><td><div class="title">{escape_html(format_number(n))}</div><div class="tag">{_("Phone number")}</div></td>'
			f'<td>{escape_html(frappe.db.get_value(LINE, n, "sim_type") or "")}</td><td></td><td></td></tr>')
	name = frappe.utils.get_fullname(user)
	return f"""<!DOCTYPE html><html><head><meta charset="utf-8">{STYLE}</head><body>
		<div class="head"><div class="logo"><img src="{_logo()}"></div><div class="qr"><img src="{qr_data_uri(url)}"></div></div>
		<h1>{escape_html(title)}</h1>
		<div><b>{escape_html(name)}</b> <span class="muted">· {escape_html(frappe.format(day, "Date"))}</span>
			{f'<span class="muted">· {escape_html(movement)}</span>' if movement else ""}</div>
		<table class="items"><tr><th>{_("Item")}</th><th>{_("Model")}</th><th>{_("Condition")}</th><th>{_("Numbers on it")}</th></tr>
			{"".join(rows) or f'<tr><td colspan="4" class="muted">{_("Nothing held.")}</td></tr>'}</table>
		<div class="sign"><div><div class="line">{_("Received by")} {escape_html(name)}</div></div>
			<div><div class="line">{_("Handed over by (IT)")}</div></div></div>
		<div class="foot">{_("Vertex International Recruitment · company property. Report anything lost or broken to IT straight away.")}</div>
	</body></html>"""


@frappe.whitelist()
def handover_slip(user: str | None = None, movement: str | None = None):
	"""Download the slip as a PDF: for a movement (Issue / Transfer to a person) or for what a person holds."""
	if movement:
		mov = frappe.get_doc("Inventory Movement", movement)
		user = mov.to_user
		if not user:
			frappe.throw(_("This movement was not to a person."))
	if not user:
		frappe.throw(_("Choose a person."))
	sc = scope()
	if not (is_staff() or sc.read_all or user == frappe.session.user or (sc.people and user in sc.people)):
		frappe.throw(_("You can only print your own slip."), frappe.PermissionError)
	frappe.local.response.filename = f"handover-{frappe.scrub(frappe.utils.get_fullname(user))}.pdf"
	frappe.local.response.filecontent = get_pdf(slip_html(user, movement), {"page-size": "A4"})
	frappe.local.response.type = "pdf"
