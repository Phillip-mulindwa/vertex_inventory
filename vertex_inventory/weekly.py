# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Weeks, holdings and IT follow-ups shared by Weekly Checks, Stock Counts and the schedulers.

Schedule times in Inventory Settings are Kampala times. On a site whose System Settings time zone is
Kampala they are used as they are; on any other site the clock is converted to Kampala wall time for
"is it due?" decisions (now()), and Kampala moments back to the site's time (to_system) wherever they
meet stored timestamps. System Settings is never changed (that would shift outreach data)."""

import random
from datetime import date, datetime, timedelta

import frappe
from frappe import _
from frappe.utils import get_time, getdate, now_datetime

from vertex_inventory.custody import SYSTEM_FLAG
from vertex_inventory.movement_rules import ASSET, LINE, LINE_DEAD

DAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
ASSET_DEAD = ("Lost or stolen", "Retired")
CLERK_ROLE = "Inventory Clerk"

# the random source for spot checks: unpredictable in production, patched in tests
rng = random.SystemRandom()


def settings():
	return frappe.get_single("Inventory Settings")


def schedule_zone() -> str:
	from vertex_inventory.vertex_inventory.doctype.inventory_settings.inventory_settings import KAMPALA

	return KAMPALA


def _convert(moment: datetime, from_zone: str, to_zone: str) -> datetime:
	import pytz

	if from_zone == to_zone:
		return moment
	return pytz.timezone(from_zone).localize(moment).astimezone(pytz.timezone(to_zone)).replace(tzinfo=None)


def to_schedule(moment: datetime) -> datetime:
	"""A site-time (System Settings) moment as Kampala wall time."""
	from frappe.utils import get_system_timezone

	return _convert(moment, get_system_timezone(), schedule_zone())


def to_system(moment: datetime) -> datetime:
	"""A Kampala wall-time moment as the site's System Settings time."""
	from frappe.utils import get_system_timezone

	return _convert(moment, schedule_zone(), get_system_timezone())


def now() -> datetime:
	"""Kampala wall time now: what every schedule time in Inventory Settings is compared with."""
	return to_schedule(now_datetime())


def week_start(day) -> date:
	day = getdate(day)
	return day - timedelta(days=day.weekday())


def on_day(moment: datetime, day_name: str | None) -> bool:
	return bool(day_name) and DAYS[moment.weekday()] == day_name


def at(week: date, day_name: str, time_value) -> datetime:
	"""The moment `day_name` at `time_value` in the week starting `week`."""
	return datetime.combine(week + timedelta(days=DAYS.index(day_name)), get_time(time_value))


def check_week(moment: datetime) -> date:
	"""The week of the most recent weekly check day on or before `moment`."""
	check_day = settings().weekly_check_day or "Friday"
	day = moment.date()
	for _back in range(7):
		if DAYS[day.weekday()] == check_day:
			return week_start(day)
		day -= timedelta(days=1)
	return week_start(moment.date())


def opens_at(week: date) -> datetime:
	s = settings()
	return at(week, s.weekly_check_day or "Friday", s.weekly_check_open or "15:00:00")


# ---------------------------------------------------------------------------------- holdings


def team_leads() -> dict[str, str]:
	"""team -> its lead, for active teams that have one."""
	return dict(frappe.get_all("Team", filters={"active": 1, "team_lead": ["is", "set"]}, fields=["name", "team_lead"],
		as_list=True))


def holdings(user: str) -> list[tuple[str, str]]:
	"""What `user` answers for: live assets and lines they hold, plus team-held ones of the teams they lead."""
	led = [team for team, lead in team_leads().items() if lead == user]
	items = []
	for doctype, dead in ((ASSET, ASSET_DEAD), (LINE, LINE_DEAD)):
		items += [(doctype, n) for n in frappe.get_all(doctype, filters={"holder": user, "holder_type": "Person",
			"status": ["not in", dead]}, pluck="name", order_by="name")]
		if led:
			items += [(doctype, n) for n in frappe.get_all(doctype, filters={"holder_type": "Team",
				"team": ["in", led], "status": ["not in", dead]}, pluck="name", order_by="name")]
	return items


def holders() -> list[str]:
	users = set()
	for doctype, dead in ((ASSET, ASSET_DEAD), (LINE, LINE_DEAD)):
		users |= set(frappe.get_all(doctype, filters={"holder_type": "Person", "holder": ["is", "set"],
			"status": ["not in", dead]}, pluck="holder"))
		teams = set(frappe.get_all(doctype, filters={"holder_type": "Team", "status": ["not in", dead]}, pluck="team"))
		users |= {lead for team, lead in team_leads().items() if team in teams}
	enabled = set(frappe.get_all("User", filters={"name": ["in", list(users) or [""]], "enabled": 1}, pluck="name"))
	return sorted(users & enabled)


def pick(pool: list, n: int, avoid=()) -> list:
	"""n random items from `pool`, preferring ones not in `avoid` (last week's picks)."""
	fresh = [x for x in pool if x not in set(avoid)]
	if len(fresh) >= n:
		return rng.sample(fresh, n)
	rest = [x for x in pool if x not in fresh]
	return fresh + rng.sample(rest, min(n - len(fresh), len(rest)))


# ------------------------------------------------------------------------------ IT follow-ups


def it_todo(description: str, item_type: str, item: str):
	"""A to-do for the IT clerks (by role), about `item`."""
	frappe.get_doc({
		"doctype": "ToDo", "description": description, "role": CLERK_ROLE, "priority": "Medium",
		"reference_type": item_type, "reference_name": item, "date": now().date(),
	}).insert(ignore_permissions=True)


def reportable(item_type: str, item: str) -> bool:
	status = frappe.db.get_value(item_type, item, "status")
	return status in (("Issued", "In store", "Needs check") if item_type == ASSET else ("Active", "Off", "At risk",
		"Disconnected", "Blocked"))


def draft_movement(movement_type: str, item_type: str, item: str, source, reason: str) -> str:
	"""A DRAFT movement for IT to review and submit, linked back to the check or count."""
	frappe.flags[SYSTEM_FLAG] = True
	try:
		doc = frappe.get_doc({
			"doctype": "Inventory Movement", "movement_type": movement_type, "reason": reason,
			"source_doctype": source.doctype, "source_name": source.name,
			"items": [{"item_type": item_type, "item": item}],
		}).insert(ignore_permissions=True)
	finally:
		frappe.flags[SYSTEM_FLAG] = False
	return doc.name


def system_movement(movement_type: str, item_type: str, item: str, reason: str) -> str:
	"""Make and submit a system-only movement (Mark at risk / Clear at risk)."""
	frappe.flags[SYSTEM_FLAG] = True
	try:
		mov = frappe.get_doc({"doctype": "Inventory Movement", "movement_type": movement_type, "reason": reason,
			"items": [{"item_type": item_type, "item": item}]})
		mov.insert(ignore_permissions=True)
		mov.flags.ignore_permissions = True
		mov.submit()
	finally:
		frappe.flags[SYSTEM_FLAG] = False
	return mov.name


def raise_lost(item_type: str, item: str, source, why: str):
	"""Not found: a draft Report lost for IT, or a to-do when it cannot be reported lost now."""
	if reportable(item_type, item):
		draft_movement("Report lost" if item_type == ASSET else "Report line lost", item_type, item, source, why)
	else:
		it_todo(_("{0}: {1} ({2} {3}).").format(why, item, source.doctype, source.name), item_type, item)
