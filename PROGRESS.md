# Progress

Resume from the first unchecked part. Each part ends with migrate + full app tests + commits.

- [x] Phases 1–3 (records, movements, finance) and the lost-line fix
- [x] Part 1 — Phase 4: weekly checks, stock counts, alerts, schedulers (149 tests OK)
- [x] Part 2 — Desk pages: IT Desk, My Items, Team Kit, Inventory Overview, Approvals (161 tests OK)
- [x] Part 3 — Asset labels (QR sticker sheet) (166 tests OK)
- [x] Part 4 — Count Day import (176 tests OK)
- [x] Part 5 — Reports (187 tests OK)
- [x] Part 6 — Device Agreement (193 tests OK)
- [x] Part 7 — Hardening, README / RUNBOOK / DEPLOY (195 tests OK, site clean)

## Part 8 — pre-deploy fixes from the browser test (2026-12-10)
Resume from the first unchecked item. Choices go in DECISIONS.md under "Pre-deploy fixes".
- [x] 1 Dialogs: no .finally on frappe.call; disable/close/refresh/re-enable on every page
- [x] 2 BYOD never company stock; only eSIM moves on BYOD
- [x] 3 Report lost: alert + one IT checklist ToDo
- [x] 4 Return of a phone with SIMs: keep with phone or remove; server refuses a person's line left in a store phone
- [x] 5 Approvals / IT Desk details, "Approved, ready to submit", Last movements timestamps
- [x] 6 Line Register "Registered under"; IT Desk accounts show the number
- [x] 7 Small fixes (dry-run errors and "No category X" are part of 11)
- [x] 8 Line card / form header: registered under, sim type, where, activated using; number search answers all
- [x] 9 UK numbers (duplicate-in-file error is part of 11), Mobile Network doctype, import duplicates, lost-line checklist by country, GBP rate warning
- [x] 10 Inventory Asset.label
- [x] 11 Count-day import in the prepared format
- [x] 12 eSIM support
- [x] 13 Mercy's Overview: Missing right now, People table
- [x] 14 Kampala schedule times, required_apps on outreach main, DEPLOY/RUNBOOK
- [x] Full suite (226 OK), migrate, build, report

## Part 9 — Redesign: Devices + Vertex look (2026-12-10)
Resume from the first unchecked item. Choices go in DECISIONS.md under "Redesign".
- [x] 0 Carry-overs: hashed bundles; Link defaults / ensure_inventory_setup (done in ca554bb)
- [x] 1 Vertex look in this app's own bundle (.vi), rail with Devices / Overview / Team Kit / My Items / Back to Operations
- [x] 2 Devices page: live search, people grid + filters + colour legend, person panel, eSIM homes
- [x] 3 Quick actions: status popover, move, change eSIM phone, mark lost, history, add number, phone menu
- [x] 4 Overview: tiles, missing by person, gadgets by team, blocks per team, people, records, reports
- [x] 5 Extras: data-quality meter, replace blocked, leaving checklist, handover slip
- [x] 6 api.dashboard_summary (60 s cache, cleared by movements)
- [x] Tests (tests/test_devices.py)
- [x] Full suite (250 OK), build, migrate, report
