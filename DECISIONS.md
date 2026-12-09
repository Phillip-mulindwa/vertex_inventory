# Decisions

Choices made where the brief left room. One line each: decision — why.

## Phase 4 (agreed defaults)
- Weekly Checks go to every Person holder of live assets/lines; team-held items go on the team lead's check; bulk is not checked — agreed default 1.
- week_start is the Monday of the check week — agreed default 2.
- "ToDo for IT" = one ToDo with role Inventory Clerk, referencing the item — agreed default 5.
- Draft movements made by checks/counts carry source_doctype/source_name — agreed default 6.
- Reminder/escalation fire at the first 15-min run on their day at or after their time; checks open on any run between open and due-by on the check day — agreed default 3.
- Escalation also sends "This week's device check did not run" (once per week) when nothing was created but someone holds items — brief change 3.
- Missed checks can still be submitted (status "Submitted late") until next week's check opens — brief change 4.
- Spot picks use random.SystemRandom (weekly.rng, patched in tests), stored on the count rows, avoiding last week's picks when enough items exist — brief change 7.
- Count types: Monthly team = team's live assets+lines; Quarterly full = all live (assets only at a location); Line check = live lines; scan takes tag, IMEI, serial or number — agreed default 8.
- Count results: scanned=Found, not scanned=Missing, Damaged or line SIM/WhatsApp unticked=Problem, added=Unexpected (to-do); Missing items that can't be reported lost get a to-do — agreed default 9.
- Airtime on an At risk line makes a system "Clear at risk" back to the status before the latest Mark at risk; cancelling the expense doesn't re-mark — brief change 10.
- Alert keys: ack per movement; take-out per item per out-date; repair per job per expected date; reorder per item per ISO week; at-risk per line per last-activity date — agreed default 11.
- Inactivity counts from the later of last_top_up and last_checked_working (else creation) — a working check also proves the line is alive.
- Weekly summary covers the Monday–Sunday week just ended; spend (expenses + purchases, UGX) is site-wide; goes to alerts_to_role users + weekly_summary_to — agreed default 12.
- Clerks get take-out and reorder alerts as well as alerts_to_role — they act on them.
- Weekly Check holders answer only through submit_check (photo required unless check mode is IT scan); a lead can't verify their own check.
- Tests freeze time with tests/utils.frozen() (patches the clock behind now_datetime, ticking) because freezegun is not installed and no packages may be added.
- Inventory Alert Log has track_changes on, like every other inventory DocType (an existing test requires it).
