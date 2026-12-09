# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""What happens the moment something is reported lost (Report lost / Report line lost).

The alert goes out at once to the alerts role (Inventory Settings) and the Inventory Approvers, and
IT gets ONE to-do holding the whole checklist: lock or wipe the phone if it is MDM-enrolled, block
every SIM/eSIM with its network, sign out or move every account that was running on it, and the
manager's write-off or charge decision. Nothing else changes by itself: Line Account statuses stay
as they are until IT acts on the checklist."""

import frappe
from frappe import _
from frappe.utils import escape_html

from vertex_inventory import alerts, weekly
from vertex_inventory.movement_rules import ASSET, LINE
from vertex_inventory.permissions import APPROVER

LOST_TYPES = ("Report lost", "Report line lost")


def network_country(network: str | None) -> str | None:
	"""UK or Uganda, from the line's Mobile Network."""
	if not network:
		return None
	if frappe.db.exists("DocType", "Mobile Network") and frappe.db.exists("Mobile Network", network):
		return frappe.db.get_value("Mobile Network", network, "country")
	return None


def block_step(line) -> str:
	"""How to block one SIM/eSIM: a police letter in Uganda, a replacement request in the UK."""
	kind = _("eSIM") if line.get("sim_type") == "eSIM" else _("SIM")
	network = line.network or _("its network")
	country = network_country(line.network)
	step = _("Block the {0} {1} with {2}").format(kind, line.name, network)
	if country == "Uganda":
		step += _(" (take the police letter to {0}; the line is re-registered on a new SIM)").format(network)
	elif country == "UK":
		step += _(" and request a replacement SIM/eSIM from the network")
	return step


def checklist(mov) -> tuple[str, list[str]]:
	"""(subject, steps) for the movement's lost items."""
	phones = [r.item for r in mov.items if r.item_type == ASSET]
	lines = [r.item for r in mov.items if r.item_type == LINE]
	steps = []
	for phone in phones:
		a = frappe.db.get_value(ASSET, phone, ["name", "label", "make", "model", "mdm_enrolled"], as_dict=True)
		what = " ".join(x for x in (a.label or a.name, a.make, a.model) if x)
		steps.append(_("Lock and wipe {0} through MDM").format(what) if a.mdm_enrolled
			else _("{0} is not MDM-enrolled: change the passwords of every account that was signed in on it").format(what))
	line_rows = frappe.get_all(LINE, filters={"name": ["in", lines or [""]]},
		fields=["name", "network", "sim_type"], order_by="name")
	steps += [block_step(l) for l in line_rows]
	accounts = frappe.get_all("Line Account", filters={"status": "Running"},
		or_filters={"running_on": ["in", phones or [""]], "line": ["in", lines or [""]]},
		fields=["line", "app", "profile_name", "running_on"], order_by="line, app")
	for acc in accounts:
		where = _(" (running on {0})").format(acc.running_on) if acc.running_on else ""
		steps.append(_("Sign out or move {0} on {1}{2}").format(acc.app, acc.line, where))
	steps.append(_("Inventory Manager: decide whether to write it off or charge the holder"))
	items = ", ".join(phones + lines)
	return _("Lost: {0}").format(items), steps


def on_lost(mov):
	"""Called after a Report lost / Report line lost is submitted."""
	if mov.movement_type not in LOST_TYPES:
		return
	subject, steps = checklist(mov)
	teams = sorted({frappe.db.get_value(r.item_type, r.item, "team") or "" for r in mov.items} - {""})
	body = "<p>{0}</p><ol>{1}</ol>".format(
		escape_html(_("Reported by {0}{1}. {2}").format(frappe.utils.get_fullname(mov.owner),
			_(" (team {0})").format(", ".join(teams)) if teams else "", mov.reason or "")),
		"".join(f"<li>{escape_html(s)}</li>" for s in steps))
	weekly.it_todo(f"<b>{escape_html(subject)}</b>{body}", "Inventory Movement", mov.name)
	people = set(alerts.role_users(weekly.settings().alerts_to_role or "Inventory Manager")) | set(
		alerts.role_users(APPROVER))
	alerts.once(f"lost:{mov.name}", "Lost", people, subject, "Inventory Movement", mov.name, message=body)
