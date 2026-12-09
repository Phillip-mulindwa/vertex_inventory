# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Asset stickers: a QR code that opens the asset on this site, and the tag in big letters.

label_sheet() returns a PDF of small stickers in a grid (A4, 3 across). The QR holds the full URL,
so the IT Desk camera scan (and any phone camera) lands on the right asset."""

import base64
import io
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import escape_html, get_url

from vertex_inventory.movement_engine import is_staff
from vertex_inventory.movement_rules import ASSET

MAX_LABELS = 600


def asset_url(name: str) -> str:
	return get_url(f"/app/inventory-asset/{quote(name)}")


def qr_data_uri(text: str) -> str:
	"""A PNG QR code as a data URI (pyqrcode + pypng ship with Frappe)."""
	import pyqrcode

	buffer = io.BytesIO()
	pyqrcode.create(text, error="M").png(buffer, scale=6, quiet_zone=2)
	return "data:image/png;base64," + base64.b64encode(buffer.getvalue()).decode()


def asset_qr(name: str) -> str:
	"""For print formats (jinja): the asset's QR as a data URI."""
	return qr_data_uri(asset_url(name))


STYLE = """
<style>
	@page { size: A4; margin: 8mm; }
	body { font-family: Helvetica, Arial, sans-serif; margin: 0; }
	table.sheet { border-collapse: separate; border-spacing: 3mm; }
	td.sticker { width: 60mm; height: 27mm; border: 0.2mm dashed #bbb; border-radius: 2mm; padding: 1.5mm;
		vertical-align: middle; page-break-inside: avoid; }
	td.sticker img { width: 23mm; height: 23mm; float: left; margin-right: 2mm; }
	.tag { font-size: 13pt; font-weight: bold; letter-spacing: 0.3pt; word-break: break-all; }
	.what { font-size: 7.5pt; color: #444; margin-top: 1mm; }
	.label { font-size: 11pt; font-weight: bold; margin-top: 0.5mm; }
	.org { font-size: 6.5pt; color: #777; margin-top: 1.5mm; }
	tr { page-break-inside: avoid; }
</style>"""


def sticker(asset) -> str:
	what = " ".join(x for x in (asset.make, asset.model) if x) or asset.category or ""
	return (f'<td class="sticker"><img src="{qr_data_uri(asset_url(asset.name))}">'
		f'<div class="tag">{escape_html(asset.name)}</div>'
		+ (f'<div class="label">{escape_html(asset.label)}</div>' if asset.get("label") else "")
		+ f'<div class="what">{escape_html(what)}</div>'
		f'<div class="org">{escape_html(_("Property of Vertex · scan to check"))}</div></td>')


def sheet_html(names: list[str], across: int = 3) -> str:
	assets = {a.name: a for a in frappe.get_all(ASSET, filters={"name": ["in", names]},
		fields=["name", "label", "make", "model", "category"])}
	cells = [sticker(assets[n]) for n in names if n in assets]
	rows = ["<tr>" + "".join(cells[i:i + across]) + "</tr>" for i in range(0, len(cells), across)]
	return f"<!DOCTYPE html><html><head><meta charset='utf-8'>{STYLE}</head><body><table class='sheet'>{''.join(rows)}</table></body></html>"


def names_for(names=None, purchase: str | None = None) -> list[str]:
	if purchase:  # stickers show no money: reading each asset is what counts (checked by the caller)
		return frappe.get_all(ASSET, filters={"purchase": purchase}, pluck="name", order_by="name")
	names = frappe.parse_json(names) if isinstance(names, str) and names.strip().startswith("[") else names
	if isinstance(names, str):
		names = [n.strip() for n in names.split(",") if n.strip()]
	return list(dict.fromkeys(names or []))


@frappe.whitelist()
def label_sheet(names=None, purchase: str | None = None):
	"""A PDF sheet of stickers for the chosen assets (or every asset of a purchase). IT only."""
	if not is_staff():
		frappe.throw(_("Only an Inventory Clerk or Manager prints labels."), frappe.PermissionError)
	names = names_for(names, purchase)
	if not names:
		frappe.throw(_("Choose at least one asset."))
	if len(names) > MAX_LABELS:
		frappe.throw(_("At most {0} labels at a time.").format(MAX_LABELS))
	for name in names:
		if not frappe.has_permission(ASSET, "read", name):
			frappe.throw(_("You cannot see {0}.").format(name), frappe.PermissionError)
	from frappe.utils.pdf import get_pdf

	frappe.local.response.filename = f"asset-labels-{purchase or len(names)}.pdf"
	frappe.local.response.filecontent = get_pdf(sheet_html(names), {"page-size": "A4", "margin-top": "8mm",
		"margin-bottom": "8mm", "margin-left": "8mm", "margin-right": "8mm"})
	frappe.local.response.type = "pdf"
