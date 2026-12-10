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

## Part 2 — screens
- Page actions call `screens.py`, which builds the same movements/repair jobs a form would (normal permissions, engine checks) — no second path that changes records.
- IT Desk "Repair" creates a Repair Job and sends it (Repair Job owns repair costs/returns); "Back from repair" stays on the Repair Job form.
- Retire / Retire line from the IT Desk are saved as drafts and sent for approval; the clerk submits after approval.
- Kits per person come from new settings Member kit / Lead kit (default Scraper kit / Team lead kit) — kit "applies_to" is free text, so no names are guessed in code.
- Team members = vertex_outreach `members(team)` plus the pair (lead + IT partner), read-only; team label from vertex_outreach `display_team()`, falling back to the team name.
- Active asset value = sum of total_cost_ugx (purchase + expenses) for assets not Lost/Retired.
- Overview "lost this month" counts items on submitted Report lost / Report line lost movements since the 1st (Kampala time).
- Pages load shared CSS/JS through app_include (small files, scoped under .vxi so Desk is untouched).

## Part 3 — labels
- Stickers 60×27 mm, 3 across on A4 (fits common label sheets and plain paper cut by hand); QR holds the full site URL of the asset.
- Only Clerks/Managers print labels; each asset must be readable. A colleague's purchase can be labelled (stickers show no money, so purchase if_owner doesn't apply).
- QR images are PNG data URIs (pyqrcode + pypng, both already Frappe dependencies) so wkhtmltopdf renders them offline.

## Part 4 — count day
- Dry run really creates every row inside a savepoint and rolls back, so it catches exactly what the import would (duplicates within the file, links, every engine rule).
- A file imports only if every row passes; one transaction per file. Rows starting with "#" (the template example) are skipped.
- Opening-stock assets are placed by a new system-only "Count in" movement (store, location required, never moved before) — Receive stays purchase-only.
- Holders are named by their login email; one notification per holder per file ("N items are recorded as yours") instead of one per movement; 24-hour ack reminders to IT are pre-claimed for imported handovers, and holders confirm on My Items.
- Line status on import is Active or Off; Blocked/At risk are left to normal movements after count day.
- "activated_using device" accepts an asset tag or the owner name of exactly one BYOD asset.
- Imports run in the web request (fine for a few hundred rows); DEPLOY.md advises splitting very large files.

## Part 5 — reports
- Export is gated by each report's ref_doctype, where only Inventory Manager has export; money reports are also limited by Report roles (Manager/Approver) and re-checked in code.
- Money reports: Losses and Write-offs (shows cost to date), Cost of Ownership, both Spend reports, Airtime per Line, Supplier Totals. Repair History has no costs so Clerks can use it (ref doctype Inventory Asset, as Repair Job is owner-only for Clerks).
- Spend by team/person uses the team and person recorded on each expense; purchases have no team so they appear only in month/category and supplier spend.
- Purchase lines are converted to UGX by the purchase's own total_ugx/total ratio (the rate frozen at submit).
- Airtime per Line flags spend on lines that are Off, Disconnected, Lost or Retired *now* (status history per day is not kept).
- Repair History flags a job when it is the third or later repair of that asset within six months.
- Warranty and Age lists live assets whose warranty ends between today and N days ahead (default 60).

## Part 6 — device agreements
- Checked on every handover to a person (Issue, Transfer, Issue line, Transfer line), not only Issue — same risk each time.
- Warning on save and submit by default; Settings "Require a device agreement" turns submit into a refusal. Optional "Current agreement version" makes only that version count.
- Count-day import is exempt (it records existing holdings, not new handovers).
- Agreements are kept by Managers and Clerks; Approvers read them. Holders don't see the list (it holds everyone's files).

## Part 7 — hardening
- Stock Count rows: expected / expected holder / scan stamps are set only by create_count and scan; rows added by hand are Unexpected.
- Count-day import checks the uploader can read the File.
- Other apps' uncommitted changes (frappe, hrms, library_management, livestock_management) predate this work (Feb–Apr 2026) and were left untouched.

## Browser-review fixes (2026-12-10)
- Count-day lines accept Active, Off, Blocked, Disconnected. Blocked needs blocked_on (not in the future) and blocked_reason; those columns are refused on other statuses.
- A blocked line is imported through a "Mark blocked" movement posted on its blocked_on date; "Mark blocked" now takes blocked_on from the movement's posting date (today unless back-dated), so history and the line agree.
- No movement could set Disconnected, so a new "Mark disconnected" line movement was added (rules table, IT Desk); like Mark active it clears any block.
- Line accounts already accepted Banned and Restricted (their Select options); now covered by a test.
- Every Link field on the custom pages and IT Desk dialogs is only_select (no "Create a new …").
- Team Kit heading shows the check day ("Check of Fri 11 Dec"), worked out from week_start and the settings' check day.
- IT Desk lookup with no match returns {not_found, message}; the page shows it inline — no exception, no console traceback.

## Pre-deploy fixes (2026-12-10)
- BYOD: every asset movement is refused on a personal phone except the system "Count in" that records it. Report lost is refused too (the brief allows only eSIM installs/removals); a lost personal phone is handled by reporting its company eSIM lines lost. A count-day BYOD row with a holder records that person as the owner (byod_owner_user) and is never issued.
- BYOD phones keep the "In store" custody status the guard gives every new asset, but are left out of free stock, kits, kit gaps and every Overview count and value.
- Report lost: one IT ToDo per movement (the phone and the SIMs auto-added to it share one checklist), plus one alert to the alerts role and the Inventory Approvers, claimed in the Alert Log so it is never sent twice. Line Account statuses are never changed by it. "Mercy's decision" is worded as the Inventory Manager's step so no person's name is hardcoded.
- Return with SIMs inside: new Inventory Movement field "SIMs inside" (sims_on_return). "Go to the store with the phone" returns each held line to the store still inside the phone; "Remove SIMs, holder keeps them" adds Remove SIM rows to the same movement. Both are auto-added rows, so cancelling the Return undoes them. With no choice, a Return of a phone holding a person's or team's line is refused. The IT Desk asks only when the phone has SIMs.
- test_shortfalls_name_the_drafts assumed no other drafts on the site; the test site has two drafts from the browser test (MOV-2026-00034/35), so the test now checks the draft is listed rather than first.
- Device agreement: warned once, when the draft is saved; submitting no longer repeats it (it still refuses when Settings require an agreement). The IT Desk saves and submits in one go, so it shows one warning.
- Team labels: worked out in this app from the Team record (display name, else "<IT partner's full name>'s team", else the lead's), so they show full names and do not depend on vertex_outreach's ops-improvements helpers.
- Check in asks for no reason. The count-day "every error in a row" and "No category X" fixes are done with item 11 (the import rewrite).
- Numbers: any E.164 is kept. A leading 0 takes the line's network country (MTN/Airtel = Uganda, EE/O2/... = UK), else Inventory Settings' default_country_code (+44). "447..." and "256..." without + are accepted. A typed number with no network (IT Desk, scan box, account files) is tried as default country, then Uganda, then UK, so Ugandan 07... numbers are still found.
- Mobile Network replaces the network Select (Phone Line and purchase units), optional. The old "UK" value maps to EE (the UK default; no better information was recorded) and "Other" to empty; each changed line gets a comment saying what it was (patch mobile_networks, safe to run twice).
- At-risk job: a network's inactivity_warning_days wins; empty falls back to inactive_line_warning_days. Lost-line checklist: police letter step for Uganda networks only; UK says request a replacement SIM/eSIM.
- Overview warns about any non-UGX currency (not only GBP) with expenses or purchases in a month that has no exchange rate, with a link to add it.
- eSIM: Phone Line.sim_type (Physical SIM / eSIM). An eSIM goes only in the "eSIM" slot and a physical SIM only in Slot 1/2; the eSIM slot holds any number of lines, Slot 1/2 one each. A device must have has_esim ticked to take an eSIM (count day ticks it when its file installs an eSIM there). The IT Desk calls the actions "Install eSIM" / "Remove eSIM" for eSIM lines.
- New report "eSIMs by Device" (Manager/Approver/Clerk), personal phones flagged and filterable. Disabling a user whose own (BYOD) phone still holds company eSIMs is refused with the list.
- Count day takes the prepared files as-is. Older template columns still work (device -> in_device, line -> number, notes -> note, item_name -> item, serial/IMEI columns). Each row lists all its problems together. Repeats inside one file (numbers, labels, IMEIs, serials) flag every row involved, naming the other lines. Raw database errors never reach the list.
- People: login email, or a full name matching exactly one enabled user. Otherwise the row error names the person (and lists the matching logins when the name is shared). Phones: label, then tag, then the owner name of exactly one BYOD phone.
- A BYOD asset row with a holder is not issued; the holder becomes byod_owner_user. A Blocked line with no blocked_on is blocked on the import day with reason "Blocked at count day". An in_device eSIM ticks has_esim on that phone. Line Account got a Notes field for the note column. A new supplier name is created as an Inventory Supplier.
- Overview "Missing right now": lost or stolen assets, lost lines, items still recorded with a holder who answered "Not with me" in their latest weekly check (or left unanswered in a Missed check), and overdue take-outs. "People" has one row per enabled person who holds something or is in an active team, people with missing items first. Phones are categories with default SIM slots (no category names assumed), counted against the phone lines of the person's kit. Laptops are categories named like "laptop". "Lost or written off" counts the distinct items reported lost while they held them. Clicking a row opens their items.
- Time zone: System Settings is never changed. Inventory Settings times are Kampala times. weekly.now() converts the site clock to Kampala wall time for every "is it due?" decision, and to_system() converts back where Kampala moments meet stored timestamps (handover reminders, take-out due time). On a Kampala site both are no-ops. The Settings form shows each time in Kampala and site time. This replaces the old "set System Settings to Kampala" warning.
- required_apps = vertex_outreach works with outreach main. Inventory uses only Team (active, team_lead, it_partner, display_name) and team_of_user / members / pair, all on main; team labels are built in this app.

## Redesign: Devices and the Vertex look (2026-12-10)
- Carry-overs: the inventory JS/CSS now load from hashed Frappe bundles (inventory.bundle.js / .css). Page files only call builders in public/js/inv/*.js. Frappe's build does not resolve CSS @import, so the stylesheet is one bundle file: part 1 is the legacy .vxi styles (IT Desk, Approvals, Count Day), part 2 is the Vertex look (.vi). The single-DocType Link defaults and ensure_inventory_setup were already done (ca554bb).
- Look: outreach's visual language (forest rail, Manrope, porcelain/mint/lime, pills, side panel) is rewritten under this app's own .vi prefix. Manrope (OFL licence included) and the Vertex logos are copied into this app's public folder. Nothing is imported from vertex_outreach, and its files are not touched.
- Words: a number is "used on" the phone its running app (Line Account) is on, else the phone its physical SIM is in. An eSIM "lives on" the phone it is installed on, else the phone that activated its account. A person's numbers are the lines they hold, or that run on a phone they hold or own. Phone names: "Phone B" in the holder's own card, "Brivia's Phone B" elsewhere, "Dorothy's phone" for a personal phone.
- Owner colours: an md5 of the owner's name, mod 10, computed on the server (devices.colour), so chips, filters, search and reports always agree. The legend lists the owners whose phones hold eSIMs.
- Moving a number with no running app creates a Line Account (app Other, activated by Unknown), so "used on" has somewhere to live. The data-quality meter then lists it for tidying.
- Holders may mark their own number blocked ("Mark blocked" is now self-service) or lost, from Devices or My Items. Only IT changes anything else.
- Replace a blocked number: the old Running accounts become Banned (if the reason says WhatsApp banned) or Logged out, and copies run on the new line. Both lines get a history note. A spare must be Active, in the store and loose.
- Leaving checklist: computed live from the records, with an IT to-do while it is open. Complete is refused until devices, numbers, company eSIMs on their personal phone, and accounts running on it are all sorted. Then an Inventory Manager may disable the user. The save runs as Administrator, because Frappe also writes the user's notification settings.
- Send for repair from a held phone: Return (Damaged, SIMs stay with the holder) and then Send to repair, in one transaction. From the store: Fault found, then Send to repair.
- Overview tiles: total = with people + office/store + missing, per Asset category that is not a group. Lost or stolen and anything in the missing list count as missing. Personal phones are never counted; they have their own "holding company eSIMs" tile.
- Data quality % = 1 - gaps / things checked (running accounts, issued company phones, live lines, kit rows). Gaps are: activation unknown or ambiguous, notes containing "check", phones with no numbers, numbers on no phone, and kit shortfalls.
- dashboard_summary cache: 60 s per scope (all / team). Every movement submit or cancel bumps a generation key, which invalidates without scanning Redis. Scanning made every movement about 5x slower in tests.
- role_home_page sends every inventory role to /app/devices. vertex_outreach's own login landing still wins for its people at login.
- The handover slip is offered after an Issue/Transfer on the IT Desk and from the phone menu's Transfer, and can be downloaded from the person panel and My Items.
