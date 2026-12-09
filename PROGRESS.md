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
- [ ] 6 Line Register "Registered under"; IT Desk accounts show the number
- [ ] 7 Small fixes (agreement warning once, item plurals, check-in reason, dry-run errors, category, names, loading)
- [ ] 8 Line card / form header: registered under, sim type, where, activated using; number search answers all
- [ ] 9 UK numbers, Mobile Network doctype, import duplicates, lost-line checklist by country, GBP rate warning
- [ ] 10 Inventory Asset.label
- [ ] 11 Count-day import in the prepared format
- [ ] 12 eSIM support
- [ ] 13 Mercy's Overview: Missing right now, People table
- [ ] 14 Kampala schedule times, required_apps on outreach main, DEPLOY/RUNBOOK
- [ ] Full suite, migrate, build, report
