# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""The Overview in plain words: gadget tiles per category, what is missing (as sentences, by person),
gadgets by team, blocks per team, people, and how complete the records are. Also feeds
vertex_inventory.api.dashboard_summary for the Operations dashboard."""

import frappe
from frappe import _
from frappe.utils import add_months, get_first_day, getdate, now_datetime

from vertex_inventory import devices, weekly
from vertex_inventory.devices import Picture, day_words, format_number, plural
from vertex_inventory.movement_engine import has_any_role
from vertex_inventory.movement_rules import ASSET, BYOD, LINE
from vertex_inventory.permissions import APPROVER, MANAGER

NO_TEAM = "__noteam__"
STORE = "__store__"


def _team_of(user, cache: dict):
	if user not in cache:
		from vertex_outreach.vertex_outreach.doctype.team.team import team_of_user

		cache[user] = team_of_user(user) if user else None
	return cache[user]


def _label(team, cache: dict) -> str:
	from vertex_inventory.screens import team_label

	if team not in cache:
		cache[team] = team_label(team) if team else ""
	return cache[team]


def _cat_words(category: str, n: int) -> str:
	word = (category or _("item")).lower()
	if n == 1 and word.endswith("s") and not word.endswith("ss"):
		word = word[:-1]
	return f"{n} {word}"


# ------------------------------------------------------------------------------ missing right now


def missing_list(p: Picture | None = None) -> list[dict]:
	"""Everything not accounted for, as sentences: lost or stolen, not confirmed or unchecked in the
	latest weekly check, overdue take-outs and overdue repairs."""
	p = p or Picture()
	now = now_datetime()
	out, seen = [], set()

	def add(kind, item_type, item, person, text, since):
		if (item_type, item) in seen:
			return
		seen.add((item_type, item))
		out.append({"kind": kind, "item_type": item_type, "item": item, "person": person or "",
			"person_name": p.name(person) if person else _("Office / store"), "text": text,
			"since": str(getdate(since)) if since else None})

	def title(item_type, item, person):
		if item_type == LINE:
			return format_number(item)
		return p.phone_name(item, own=True) if item in p.assets else item

	lost_on = dict(frappe.db.sql("""select i.item, max(m.posting_datetime) from `tabInventory Movement Item` i
		join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
		where m.docstatus = 1 and m.movement_type in ('Report lost', 'Report line lost') group by i.item"""))
	for a in p.assets.values():
		if a.status == "Lost or stolen" and a.ownership != BYOD:
			when = lost_on.get(a.name)
			add("lost", ASSET, a.name, a.holder if a.holder_type == "Person" else None,
				_("{0} reported lost {1}").format(title(ASSET, a.name, None), _on(when, now)), when)
	for n, l in p.lines.items():
		if l.status == "Lost":
			when = lost_on.get(n)
			add("lost", LINE, n, p.person(l), _("{0} reported lost {1}").format(format_number(n), _on(when, now)), when)
	latest = frappe.db.sql("""select c.name, c.holder, c.status, c.week_start from `tabWeekly Check` c
		join (select holder, max(week_start) as week_start from `tabWeekly Check` group by holder) x
		on x.holder = c.holder and x.week_start = c.week_start""", as_dict=True)
	check_day = weekly.settings().weekly_check_day or "Friday"
	for c in latest:
		day = weekly.at(c.week_start, check_day, "00:00:00").date()
		for r in frappe.get_all("Weekly Check Row", filters={"parent": c.name, "parenttype": "Weekly Check"},
				fields=["item_type", "item", "answer"]):
			if frappe.db.get_value(r.item_type, r.item, "holder") != c.holder:
				continue
			name = title(r.item_type, r.item, c.holder)
			if r.answer == "Not with me":
				add("unverified", r.item_type, r.item, c.holder, _("{0} not confirmed in {1}'s check").format(
					name, _(day.strftime("%A"))), day)
			elif c.status == "Missed" and not r.answer:
				add("missed", r.item_type, r.item, c.holder, _("{0} not checked: {1}'s check was missed").format(
					name, _(day.strftime("%A"))), day)
	for a in p.assets.values():
		if a.out_overdue:
			add("takeout", ASSET, a.name, a.holder, _("{0} taken out {1}, not checked in").format(
				title(ASSET, a.name, a.holder), day_words(a.out_since, now)), a.out_since)
	from vertex_inventory.vertex_inventory.doctype.repair_job.repair_job import overdue_jobs

	for job in overdue_jobs():
		j = frappe.db.get_value("Repair Job", job, ["asset", "repairer", "expected_return"], as_dict=True)
		if j and j.asset:
			add("repair", ASSET, j.asset, None, _("{0} at {1}, due back {2}").format(
				title(ASSET, j.asset, None), j.repairer or _("the repairer"), day_words(j.expected_return, now)),
				j.expected_return)
	return out


def _on(when, now) -> str:
	if not when:
		return ""
	words = day_words(when, now)
	return words if words in (_("today"), _("yesterday")) else _("on {0}").format(words)


def missing_by_person(items: list[dict]) -> list[dict]:
	groups: dict[str, dict] = {}
	for m in items:
		g = groups.setdefault(m["person"] or STORE, {"person": m["person"], "name": m["person_name"], "items": []})
		g["items"].append(m)
	return sorted(groups.values(), key=lambda g: (not g["person"], g["name"].lower()))


# ------------------------------------------------------------------------------ tiles


def tiles(p: Picture, missing: list[dict], team: str | None = None) -> dict:
	"""Company gadgets per category: total = with people + office/store + missing. Personal (BYOD)
	phones are never company gadgets; they only have their own tile (holding company eSIMs)."""
	cats = frappe.get_all("Inventory Category", filters={"tracking": "Asset", "is_group": 0}, pluck="name",
		order_by="lft")
	missing_assets = {m["item"] for m in missing if m["item_type"] == ASSET}
	teams: dict = {}
	rows = {c: {"category": c, "total": 0, "with_people": 0, "store": 0, "missing": 0} for c in cats}
	for a in p.assets.values():
		if a.ownership == BYOD:
			continue
		if team and _asset_team(a, teams) != team:
			continue
		r = rows.setdefault(a.category, {"category": a.category, "total": 0, "with_people": 0, "store": 0, "missing": 0})
		r["total"] += 1
		if a.name in missing_assets or a.status == "Lost or stolen":
			r["missing"] += 1
		elif a.holder_type in ("Person", "Team") and a.status == "Issued":
			r["with_people"] += 1
		else:
			r["store"] += 1
	personal = {l.in_device for l in p.lines.values() if l.sim_type == "eSIM" and l.location_kind == "In phone"
		and l.in_device in p.assets and p.assets[l.in_device].ownership == BYOD}
	if team:
		personal = {d for d in personal if _team_of(p.assets[d].byod_owner_user, teams) == team}
	return {"categories": [r for r in rows.values() if r["total"] or r["category"] in cats],
		"personal_phones_with_esims": len(personal)}


def _asset_team(a, cache):
	if a.holder_type == "Team":
		return a.team
	if a.holder_type == "Person":
		return _team_of(a.holder, cache)
	return None


# ------------------------------------------------------------------------------ gadgets by team


def gadgets_by_team(p: Picture, team_filter: str | None = None) -> list[dict]:
	"""Company gadgets only (no numbers): by team, then No team, then Office / store."""
	teams, labels = {}, {}
	groups: dict[str, dict] = {}
	for a in sorted(p.assets.values(), key=lambda a: p.base(a)):
		if a.ownership == BYOD or a.status == "Lost or stolen":
			continue
		if a.holder_type == "Person" and a.holder:
			team = _team_of(a.holder, teams)
			key, row_key, row_name = team or NO_TEAM, a.holder, p.name(a.holder)
		elif a.holder_type == "Team" and a.team:
			key, row_key, row_name = a.team, f"team:{a.team}", _("Held by the team")
		else:
			key, row_key, row_name = STORE, f"loc:{a.location or ''}", a.location or _("Store")
		if team_filter and key != team_filter:
			continue
		g = groups.setdefault(key, {"key": key, "people": {}})
		r = g["people"].setdefault(row_key, {"user": a.holder if a.holder_type == "Person" else "", "name": row_name,
			"counts": {}, "items": []})
		r["counts"][a.category] = r["counts"].get(a.category, 0) + 1
		note = ""
		if a.out_overnight:
			note = _("Taken home {0}").format(day_words(a.out_since)) + (_(" · overdue") if a.out_overdue else "")
		r["items"].append({"asset": a.name, "title": p.base(a), "model": " ".join(x for x in (a.make, a.model) if x),
			"category": a.category, "condition": a.condition or "", "status": a.status, "note": note})
	out = []
	for key, g in groups.items():
		people = sorted(g["people"].values(), key=lambda r: r["name"].lower())
		totals: dict = {}
		for r in people:
			for c, n in r["counts"].items():
				totals[c] = totals.get(c, 0) + n
			r["chips"] = [_cat_words(c, n) for c, n in sorted(r["counts"].items())]
		label = _("No team") if key == NO_TEAM else _("Office / store") if key == STORE else _label(key, labels)
		persons = sum(1 for r in people if r["user"])
		head = [plural(persons, _("person"), _("people"))] if key != STORE else []
		head += [_cat_words(c, n) for c, n in sorted(totals.items())]
		out.append({"key": key, "label": label, "summary": " · ".join(head), "rows": people,
			"order": 2 if key == STORE else 1 if key == NO_TEAM else 0})
	out.sort(key=lambda g: (g["order"], g["label"].lower()))
	return out


# ------------------------------------------------------------------------------ blocks per team


def block_rate(p: Picture, team_filter: str | None = None) -> dict:
	now = now_datetime()
	this = get_first_day(now.date())
	last = add_months(this, -1)
	rows = frappe.db.sql("""select i.item, m.posting_datetime, m.reason, i.before_state
		from `tabInventory Movement Item` i
		join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
		where m.docstatus = 1 and m.movement_type = 'Mark blocked' and m.posting_datetime >= %s
		order by m.posting_datetime desc""", last, as_dict=True)
	teams, labels = {}, {}
	per: dict = {}
	latest = []
	for r in rows:
		before = frappe.parse_json(r.before_state or "{}") or {}
		holder = before.get("holder") if before.get("holder_type") == "Person" else None
		team = before.get("team") if before.get("holder_type") == "Team" else _team_of(holder, teams)
		if team_filter and team != team_filter:
			continue
		key = team or NO_TEAM
		t = per.setdefault(key, {"team": key, "label": _label(team, labels) if team else _("No team"), "this_month": 0,
			"last_month": 0, "lines": 0})
		if getdate(r.posting_datetime) >= this:
			t["this_month"] += 1
		else:
			t["last_month"] += 1
		if len(latest) < 8:
			latest.append({"number": format_number(r.item), "person": p.name(holder) if holder else "",
				"reason": r.reason or "", "day": day_words(r.posting_datetime, now)})
	for l in p.lines.values():
		person = p.person(l)
		team = _team_of(person, teams) if person else (l.team if l.holder_type == "Team" else None)
		if team_filter and team != team_filter:
			continue
		key = team or NO_TEAM
		if key in per:
			per[key]["lines"] += 1
	return {"teams": sorted(per.values(), key=lambda t: (t["team"] == NO_TEAM, t["label"].lower())), "latest": latest,
		"this_month": this.strftime("%B"), "last_month": last.strftime("%B")}


# ------------------------------------------------------------------------------ data quality


UNKNOWN = ("", "unknown", "?", "not sure", "n/a", "na", "-")


def data_quality(p: Picture | None = None) -> dict:
	"""How complete the records are, and the real gaps, each with a one-tap fix."""
	p = p or Picture()
	gaps, checked = [], 0
	for n, accs in p.accounts.items():
		if n not in p.lines:
			continue
		for acc in accs:
			if acc.status != "Running":
				continue
			checked += 1
			person = (acc.activated_using_person or "").strip()
			if person.lower() in UNKNOWN or "/" in person or " or " in person.lower():
				gaps.append({"kind": "activation", "fix": "home", "line": n, "title": _("Who activated {0}?").format(
					format_number(n)), "detail": _("{0} on {1}: activation phone {2}").format(acc.app, format_number(n),
					_("unknown") if person.lower() in UNKNOWN else _("unclear ({0})").format(person))})
	for doctype, label in ((ASSET, _("device")), (LINE, _("number")), ("Line Account", _("account"))):
		for r in frappe.get_all(doctype, filters={"notes": ["like", "%check%"]}, fields=["name", "notes"]):
			if doctype == LINE and r.name not in p.lines:
				continue
			title = format_number(r.name) if doctype == LINE else p.phone_name(r.name) if doctype == ASSET else r.name
			gaps.append({"kind": "note", "fix": "note", "doctype": doctype, "name": r.name, "note": r.notes,
				"title": _("Note on {0} says check").format(title), "detail": frappe.utils.strip_html(r.notes)[:140]})
	used = {p.used_on(l) for l in p.lines.values()}
	for a in p.assets.values():
		if a.ownership != BYOD and a.category in p.phone_cats and a.status == "Issued":
			checked += 1
			if a.name not in used:
				gaps.append({"kind": "empty_phone", "fix": "add", "asset": a.name,
					"title": _("{0} has no numbers").format(p.phone_name(a.name)), "detail": _("Add the numbers it uses.")})
	for n, l in p.lines.items():
		if l.status in ("Lost",):
			continue
		checked += 1
		if not p.used_on(l):
			r = p.row(n)
			gaps.append({"kind": "loose", "fix": "move", "line": n, "title": _("{0} is not on a phone").format(r["display"]),
				"detail": (_("Used by {0}").format(r["person_name"]) if r["person"] else _("Not given to anyone"))})
	from vertex_inventory.screens import kit_rows

	for team in frappe.get_all("Team", filters={"active": 1}, pluck="name"):
		try:
			rows = kit_rows(team)
		except Exception:
			continue
		for r in rows:
			checked += 1
			if r["gaps"]:
				gaps.append({"kind": "kit", "fix": "kit", "user": r["user"], "title": _("{0} is short of kit").format(r["name"]),
					"detail": ", ".join(_cat_words(c, n) for c, n in r["gaps"].items()) + _(" missing")})
	percent = 100 if not checked else max(0, round(100 * (1 - len(gaps) / max(checked, len(gaps)))))
	return {"percent": percent, "gaps": gaps, "checked": checked}


# ------------------------------------------------------------------------------ the page


@frappe.whitelist()
def overview_page():
	user = frappe.session.user
	if not (user == "Administrator" or has_any_role(user, MANAGER, APPROVER)):
		frappe.throw(_("Only an Inventory Manager or Approver sees the overview."), frappe.PermissionError)
	p = Picture()
	missing = missing_list(p)
	sc = devices.scope(user)
	from vertex_inventory.screens import missing_rates, waiting_approvals

	return {"tiles": tiles(p, missing), "missing": missing_by_person(missing), "teams": gadgets_by_team(p),
		"blocks": block_rate(p), "people": devices.people_cards(p, sc), "quality": data_quality(p),
		"can_act": sc.can_act, "approvals": waiting_approvals(user), "missing_rates": missing_rates()}

