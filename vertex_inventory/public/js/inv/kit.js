// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// The shared Vertex-look components for Devices, Overview, Team Kit and My Items: the page frame
// (green rail), person card, phone card, number row, chips, popovers, slide-in panel and every
// quick action (status, move, eSIM home, add number, replace, history, leaving, phone menu).
// The server decides what anyone may do; buttons are only hidden to keep the screen calm.

frappe.provide("vertex_inventory.vi");
frappe.provide("vertex_inventory.pages");

(function (vi) {
	const D = "vertex_inventory.devices.";
	const esc = (v) => frappe.utils.escape_html(v == null ? "" : String(v));
	vi.esc = esc;
	vi.D = D;
	vi.call = (method, args = {}) => vertex_inventory.ui.call(method.includes(".") ? method : D + method, args);

	const svg = (body, size = 18) =>
		`<svg width="${size}" height="${size}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${body}</svg>`;
	vi.ICONS = {
		devices: svg('<rect x="6" y="2" width="12" height="20" rx="2.5"/><path d="M11 18h2"/>'),
		overview: svg('<rect x="3" y="3" width="7" height="9" rx="2"/><rect x="14" y="3" width="7" height="5" rx="2"/><rect x="14" y="12" width="7" height="9" rx="2"/><rect x="3" y="16" width="7" height="5" rx="2"/>'),
		team: svg('<circle cx="9" cy="8" r="3"/><circle cx="17" cy="9" r="2.5"/><path d="M3 19c0-3 3-5 6-5s6 2 6 5M15 19c0-2 1.5-3.5 4-3.5"/>'),
		mine: svg('<circle cx="12" cy="8" r="4"/><path d="M4 21c0-4 4-6 8-6s8 2 8 6"/>'),
		back: svg('<path d="M15 18l-6-6 6-6"/>'),
		search: svg('<circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/>', 20),
		phone: svg('<rect x="7" y="2" width="10" height="20" rx="2"/><path d="M11 18h2"/>', 15),
		laptop: svg('<rect x="4" y="5" width="16" height="11" rx="1.5"/><path d="M2 19h20"/>', 15),
		box: svg('<path d="M3 7l9-4 9 4-9 4-9-4z"/><path d="M3 7v10l9 4 9-4V7"/>', 15),
		more: svg('<circle cx="5" cy="12" r="1.6"/><circle cx="12" cy="12" r="1.6"/><circle cx="19" cy="12" r="1.6"/>'),
		plus: svg('<path d="M12 5v14M5 12h14"/>', 16),
		print: svg('<path d="M6 9V3h12v6"/><rect x="4" y="9" width="16" height="8" rx="2"/><path d="M7 14h10v7H7z"/>', 16),
	};

	// ------------------------------------------------------------------ frame
	const NAV = [
		{ key: "devices", label: __("Devices"), icon: "devices" },
		{ key: "inventory-overview", label: __("Overview"), icon: "overview" },
		{ key: "team-kit", label: __("Team Kit"), icon: "team" },
		{ key: "my-items", label: __("My Items"), icon: "mine" },
	];
	const may_open = (key) => !!(frappe.boot.page_info || {})[key] || key === "my-items";

	vi.shell = function (wrapper, active, title, sub) {
		const page = frappe.ui.make_app_page({ parent: wrapper, title, single_column: true });
		$(wrapper).addClass("vi vi-frame");
		const links = NAV.filter((n) => may_open(n.key))
			.map((n) => `<a href="/app/${n.key}" class="${n.key === active ? "on" : ""}" ${n.key === active ? 'aria-current="page"' : ""}>${vi.ICONS[n.icon]}${esc(n.label)}</a>`)
			.join("");
		const ops = (frappe.boot.page_info || {})["ops-dashboard"] ? "/app/ops-dashboard" : "/app";
		const $app = $(`<div class="vi-app">
			<aside class="vi-rail" aria-label="${__("Inventory navigation")}">
				<a href="/app/${active}"><img class="vi-logo" src="/assets/vertex_inventory/images/vertex-logo-horizontal-white.png" alt="${__("Vertex International Recruitment")}"></a>
				<nav class="vi-nav">${links}</nav>
				<div class="vi-rail-sep"></div>
				<a class="vi-back" href="${ops}">${vi.ICONS.back}${__("Back to Operations")}</a>
			</aside>
			<main class="vi-main">
				<div class="vi-top"><div><h1>${esc(title)}</h1><div class="vi-sub">${esc(sub || "")}</div></div><div class="vi-actions vi-top-actions"></div></div>
				<div class="vi-body"></div>
			</main>
		</div>`).appendTo(page.body);
		return { page, $main: $app.find(".vi-main"), $body: $app.find(".vi-body"), $actions: $app.find(".vi-top-actions"),
			set_title: (t, s) => { $app.find(".vi-top h1").text(t); $app.find(".vi-sub").text(s || ""); } };
	};

	// ------------------------------------------------------------------ small parts
	vi.initials = (name) => {
		const parts = String(name || "").split("@")[0].split(/[\s.]+/).filter(Boolean);
		if (!parts.length) return "?";
		return (parts[0][0] + (parts.length > 1 ? parts[parts.length - 1][0] : parts[0][1] || "")).toUpperCase();
	};
	vi.plural = (n, one, many) => `${n} ${Number(n) === 1 ? one : many || one + "s"}`;
	vi.skeleton = (cards = 6) =>
		`<div class="vi-grid" aria-busy="true" aria-label="${__("Loading")}">${Array.from({ length: cards }, () =>
			`<div class="vi-skel-card"><div class="vi-skel" style="width:60%"></div><div class="vi-skel" style="width:85%"></div><div class="vi-skel" style="width:40%"></div></div>`).join("")}</div>`;
	vi.empty = (text, ok) => `<div class="vi-empty ${ok ? "ok" : ""}">${esc(text)}</div>`;
	vi.home_chip = (h, count) => {
		if (!h) return `<span class="vi-chip vi-cx">${__("eSIM home not recorded")}</span>`;
		const cls = h.colour >= 0 ? `vi-c${h.colour}` : "vi-cx";
		return `<span class="vi-chip ${cls}" title="${esc(__("eSIM lives on {0}", [h.name]))}"><span class="dot"></span>${esc(h.name)}${count != null ? ` · <b>${count}</b>` : ""}</span>`;
	};
	vi.status = (r, can) =>
		can
			? `<button type="button" class="vi-status ${r.tone}" data-status="${esc(r.number)}" aria-haspopup="menu" aria-label="${esc(__("Status {0}, change", [__(r.status)]))}">${esc(__(r.status))}</button>`
			: `<span class="vi-status ${r.tone}">${esc(__(r.status))}</span>`;

	// every number row rendered is kept here, so menus can find it again
	vi.rows = {};
	vi.num_row = function (r, opts = {}) {
		vi.rows[r.number] = r;
		const can_status = opts.can_act || (opts.me && r.person === opts.me);
		const where = [];
		if (r.esim) where.push(`${r.home ? `<span class="vi-small vi-muted">${__("eSIM on")}</span> ` : ""}${vi.home_chip(r.home)}`);
		else if (r.in_slot) where.push(`<span class="vi-chip">${esc(__("SIM · {0}", [r.in_slot]))}</span>`);
		if (opts.show_person && r.person_name) where.push(`<span class="vi-who-uses">${esc(__("used by {0}", [r.person_name]))}</span>`);
		if (opts.show_phone && r.used_on_name) where.push(`<span class="vi-who-uses">${esc(__("on {0}", [r.used_on_name]))}</span>`);
		if (r.status === "Blocked" && r.blocked_reason) where.push(`<span class="vi-small" style="color:var(--vi-red)">${esc(r.blocked_reason)}</span>`);
		return `<li class="vi-num" data-line="${esc(r.number)}">
			<span class="vi-digits">${esc(r.display)}</span>
			<span class="vi-app-name">${esc(r.apps.join(", ") || (r.esim ? "eSIM" : __("SIM")))}</span>
			<span class="vi-where">${where.join(" ")}</span>
			<span class="vi-st">${vi.status(r, can_status)}</span>
			<span class="vi-more">${can_status || opts.can_act ? `<button type="button" class="vi-icon-btn" data-more="${esc(r.number)}" aria-haspopup="menu" aria-label="${esc(__("More for {0}", [r.display]))}">${vi.ICONS.more}</button>` : `<button type="button" class="vi-icon-btn" data-history-type="Phone Line" data-history="${esc(r.number)}" aria-label="${esc(__("History of {0}", [r.display]))}">${vi.ICONS.more}</button>`}</span>
		</li>`;
	};

	vi.phone_card = function (ph, opts = {}) {
		const nums = ph.numbers || [];
		const out = ph.out ? `<div class="vi-note">${esc(ph.out_overdue ? __("Taken home {0}, not checked in", [ph.out_since]) : __("Taken home {0}", [ph.out_since]))}</div>` : "";
		const missing = ph.missing ? `<div class="vi-note" style="color:var(--vi-red)">${esc(ph.missing)}</div>` : "";
		const hosts = ph.personal && ph.hosts ? `<div class="vi-note">${esc(__("Company eSIMs live on this personal phone: {0}. Move them before this person leaves.", [ph.hosts]))}</div>` : "";
		return `<section class="vi-phone ${ph.personal ? "personal" : ""}" aria-label="${esc(ph.title)}">
			<div class="vi-phone-head">
				<div><div class="vi-phone-title">${esc(ph.title)}${ph.model ? `<small>${esc(ph.model)}</small>` : ""}</div>
					<div class="vi-tag">${esc(ph.tag)}${ph.status && ph.status !== "Issued" ? ` · ${esc(__(ph.status))}` : ""}</div></div>
				<div class="vi-actions">
					${opts.can_act ? `<button type="button" class="vi-btn sm" data-add-number="${esc(ph.asset)}">${vi.ICONS.plus}${__("Add number")}</button>` : ""}
					${opts.can_act && !ph.personal ? `<button type="button" class="vi-icon-btn" data-phone-more="${esc(ph.asset)}" aria-haspopup="menu" aria-label="${esc(__("More for {0}", [ph.title]))}">${vi.ICONS.more}</button>` : ""}
					${opts.self && !ph.personal ? `<button type="button" class="vi-icon-btn" data-self-more="${esc(ph.asset)}" aria-haspopup="menu" aria-label="${esc(__("More for {0}", [ph.title]))}">${vi.ICONS.more}</button>` : ""}
				</div>
			</div>
			${missing}${out}${hosts}
			${nums.length ? `<ul class="vi-nums">${nums.map((r) => vi.num_row(r, opts)).join("")}</ul>` : `<div class="vi-empty" style="padding:14px">${__("No numbers on this phone.")}</div>`}
		</section>`;
	};

	vi.person_card = function (c) {
		const homes = c.homes && c.homes.length
			? `<div><div class="vi-homes-label">${__("eSIMs live on")}</div><div class="vi-chips">${c.homes.map((h) => vi.home_chip(h.asset === "__none__" ? null : h, h.count)).join("")}</div></div>`
			: "";
		const icons = [
			c.laptops ? `<span>${vi.ICONS.laptop}${vi.plural(c.laptops, __("laptop"))}</span>` : "",
			c.other ? `<span>${vi.ICONS.box}${vi.plural(c.other, __("other item"), __("other items"))}</span>` : "",
			c.missing ? `<span style="color:var(--vi-red);font-weight:700">${esc(vi.plural(c.missing, __("missing item"), __("missing items")))}</span>` : "",
		].filter(Boolean).join("");
		const counts = [vi.plural(c.phones, __("phone")), vi.plural(c.numbers, __("number")),
			c.blocked ? `<span class="bad">${esc(__("{0} blocked", [c.blocked]))}</span>` : ""].filter(Boolean).join(" · ");
		return `<button type="button" class="vi-person ${c.missing ? "alert" : ""}" data-person="${esc(c.user)}">
			<div class="vi-who"><div class="vi-av">${esc(vi.initials(c.name))}</div>
				<div style="min-width:0"><div class="vi-name">${esc(c.name)}</div><div class="vi-team">${esc(c.team_label || __("No team"))}</div></div></div>
			<div class="vi-counts">${counts}</div>
			${icons ? `<div class="vi-icons">${icons}</div>` : ""}
			${homes}
		</button>`;
	};

	// ------------------------------------------------------------------ overlays
	vi.side = function (title) {
		$(".vi-side-back").remove();
		const back_to = document.activeElement;
		const $wrap = $(`<div class="vi vi-side-back"><aside class="vi-side" role="dialog" aria-modal="true" aria-label="${esc(title)}">
			<header class="vi-side-head"><h2></h2><div class="vi-actions"><span class="vi-side-actions vi-actions"></span><button type="button" class="vi-x" aria-label="${__("Close")}">&times;</button></div></header>
			<div class="vi-side-body">${vi.skeleton(2)}</div></aside></div>`).appendTo(document.body);
		$wrap.find("h2").text(title);
		const close = () => { $wrap.remove(); $(document).off("keydown.viside"); if (back_to && back_to.focus) back_to.focus(); };
		$wrap.on("click", (e) => e.target === $wrap[0] && close());
		$wrap.find(".vi-x").on("click", close).trigger("focus");
		$(document).on("keydown.viside", (e) => e.key === "Escape" && !$(".vi-pop").length && !$(".modal.show").length && close());
		return { $wrap, $body: $wrap.find(".vi-side-body"), $actions: $wrap.find(".vi-side-actions"), close,
			set_title: (t) => $wrap.find("h2").text(t) };
	};

	vi.pop = function (anchor, items, title) {
		$(".vi-pop").remove();
		const $pop = $(`<div class="vi vi-pop" role="menu">${title ? `<div class="vi-pop-title">${esc(title)}</div>` : ""}</div>`);
		items.forEach((it) => {
			if (it === "-") return $pop.append("<hr>");
			$(`<button type="button" role="menuitem" class="${it.danger ? "danger" : ""}">${esc(it.label)}</button>`)
				.on("click", () => { close(); it.run(); }).appendTo($pop);
		});
		$pop.appendTo(document.body);
		const r = anchor.getBoundingClientRect();
		const w = $pop.outerWidth();
		$pop.css({ top: r.bottom + window.scrollY + 6, left: Math.max(8, Math.min(r.left + window.scrollX, window.innerWidth - w - 8)) });
		$pop.find("button").first().trigger("focus");
		function close() { $pop.remove(); $(document).off(".vipop"); anchor.focus && anchor.focus(); }
		setTimeout(() => {
			$(document).on("click.vipop", (e) => !$pop[0].contains(e.target) && close());
			$(document).on("keydown.vipop", (e) => {
				if (e.key === "Escape") close();
				if (e.key === "ArrowDown" || e.key === "ArrowUp") {
					const b = $pop.find("button").toArray();
					const i = b.indexOf(document.activeElement);
					b[(i + (e.key === "ArrowDown" ? 1 : b.length - 1)) % b.length].focus();
					e.preventDefault();
				}
			});
		});
		return close;
	};

	// A one-step dialog in the Vertex look: body HTML, Confirm disabled while sending, closes on
	// success, stays open (Confirm enabled again) on an error.
	vi.modal = function ({ title, html, label, send, done, secondary }) {
		const d = new frappe.ui.Dialog({ title, fields: [{ fieldtype: "HTML", fieldname: "body" }],
			primary_action_label: label || __("Save"),
			primary_action() {
				d.disable_primary_action();
				Promise.resolve().then(() => send(d.$body, d)).then((r) => {
					if (r === false) return d.enable_primary_action();
					d.hide();
					done && done(r);
				}).catch(() => d.enable_primary_action());
			} });
		d.$wrapper.addClass("vi");
		d.$body = d.fields_dict.body.$wrapper;
		d.$body.html(html);
		if (secondary) d.set_secondary_action_label(secondary.label), d.set_secondary_action(() => secondary.run(d));
		d.show();
		setTimeout(() => d.$body.find("input,select,textarea,button").first().trigger("focus"), 200);
		return d;
	};

	// chips to pick one value; returns the HTML. Clicking sets aria-pressed on the chosen one.
	vi.pick = (name, options, value) => `<div class="vi-pick" role="radiogroup" data-pick="${esc(name)}">${options.map((o) =>
		`<button type="button" class="vi-chip ${o.cls || ""}" role="radio" data-value="${esc(o.value)}" aria-pressed="${o.value === value}" aria-checked="${o.value === value}">${o.dot ? '<span class="dot"></span>' : ""}${esc(o.label)}</button>`).join("")}</div>`;
	$(document).on("click", ".vi-pick button", function () {
		const $g = $(this).closest(".vi-pick");
		$g.find("button").attr({ "aria-pressed": "false", "aria-checked": "false" });
		$(this).attr({ "aria-pressed": "true", "aria-checked": "true" });
		$g.trigger("vi-picked", [$(this).data("value")]);
	});
	vi.picked = ($body, name) => {
		const v = $body.find(`[data-pick="${name}"] [aria-pressed="true"]`).data("value");
		return v == null ? "" : String(v);
	};

	// ------------------------------------------------------------------ data for dialogs
	let pickers = null;
	vi.pickers = (fresh) => (pickers && !fresh ? Promise.resolve(pickers) : vi.call("pickers").then((p) => (pickers = p)));
	const phone_options = (p, filter) => p.phones.filter(filter || (() => true)).map((ph) => ({ value: ph.asset, label: ph.name, cls: ph.colour >= 0 ? `vi-c${ph.colour}` : "", dot: true }));
	const home_options = (p) => [...phone_options(p), { value: "__none__", label: __("Not recorded"), cls: "vi-cx" }];

	// ------------------------------------------------------------------ actions
	// ctx.refresh() reloads whatever page or panel the action was started from.
	vi.actions = {
		status(anchor, r, ctx) {
			const items = [{ label: __("Active"), run: () => vi.actions.set(r, "Active", ctx) },
				{ label: __("Blocked"), danger: true, run: () => vi.actions.block(r, ctx) }];
			if (!ctx.can_act) items.shift();
			vi.pop(anchor, items, __("{0} is {1}", [r.display, __(r.status)]));
		},
		// the search result's one button: Mark active if blocked, else Mark blocked (asks why)
		quick(r, ctx) {
			return r.status === "Blocked" ? vi.actions.set(r, "Active", ctx) : vi.actions.block(r, ctx);
		},
		after_status(res, ctx) {
			frappe.show_alert({ message: esc(__("{0} is now {1}", [res.line.display, __(res.line.status)])), indicator: "green" });
			ctx.refresh();
			if (res.offer_replace) vi.actions.offer_replace(res.line, ctx);
		},
		set(r, status, ctx) {
			return vi.call("set_status", { line: r.number, status }).then((res) => vi.actions.after_status(res, ctx));
		},
		block(r, ctx) {
			const after = (res) => vi.actions.after_status(res, ctx);
			vi.modal({ title: __("Why is {0} blocked?", [r.display]), label: __("Mark blocked"),
				html: `${vi.pick("reason", (ctx.block_reasons || ["WhatsApp banned", "Network blocked", "Lost", "Other"]).map((x) => ({ value: x, label: __(x) })), "")}
					<label class="vi-field-label" for="vi-other">${__("Details (optional)")}</label><input id="vi-other" class="vi-input" name="other">`,
				send: ($b) => {
					const pick = vi.picked($b, "reason");
					const other = $b.find("[name=other]").val().trim();
					if (!pick && !other) { frappe.msgprint(__("Pick a reason.")); return false; }
					const reason = [pick && pick !== "Other" ? pick : "", other].filter(Boolean).join(": ") || pick;
					return vi.call("set_status", { line: r.number, status: "Blocked", reason });
				},
				done: after });
		},
		more(anchor, r, ctx) {
			const items = [];
			if (ctx.can_act) {
				items.push({ label: __("Move to another phone"), run: () => vi.actions.move(r, ctx) });
				if (r.esim) items.push({ label: __("Change eSIM phone"), run: () => vi.actions.home(r, ctx) });
				if (r.status === "Blocked") items.push({ label: __("Replace with a spare"), run: () => vi.actions.replace(r, ctx) });
				if (r.status !== "Off") items.push({ label: __("Switch off"), run: () => vi.call("set_status", { line: r.number, status: "Off" }).then(() => ctx.refresh()) });
			}
			items.push({ label: __("Mark lost"), danger: true, run: () => vi.actions.lost(r, ctx) });
			items.push("-", { label: __("History"), run: () => vi.actions.history("Phone Line", r.number) });
			vi.pop(anchor, items, r.display);
		},
		lost(r, ctx) {
			vi.modal({ title: __("Mark {0} lost", [r.display]), label: __("Mark lost"),
				html: `<p>${__("The number is marked lost and IT is told. Block it with the network as well.")}</p>
					<label class="vi-field-label" for="vi-why">${__("What happened?")}</label><textarea id="vi-why" class="vi-input" name="why"></textarea>`,
				send: ($b) => vi.call("mark_lost", { line: r.number, reason: $b.find("[name=why]").val() }),
				done: () => { frappe.show_alert({ message: esc(__("{0} marked lost", [r.display])), indicator: "orange" }); ctx.refresh(); } });
		},
		move(r, ctx) {
			vi.pickers().then((p) => {
				vi.modal({ title: __("Move {0}", [r.display]), label: __("Move"),
					html: `<span class="vi-field-label">${__("To whom?")}</span>${vi.pick("person", p.people.map((x) => ({ value: x.user, label: x.name })), r.person)}
						<span class="vi-field-label">${__("Which phone?")}</span><div class="vi-phones-for"></div>`,
					send: ($b) => {
						const phone = vi.picked($b, "phone");
						if (!phone) { frappe.msgprint(__("Pick the phone.")); return false; }
						return vi.call("move_number", { line: r.number, phone });
					},
					done: (res) => { frappe.show_alert({ message: esc(res.line.sentence), indicator: "green" }); ctx.refresh(); } });
				const $d = $(".modal.show .vi-phones-for").last();
				const show = (user) => $d.html(vi.pick("phone", phone_options(p, (ph) => ph.user === user), r.used_on) || vi.empty(__("No phones.")));
				show(r.person);
				$d.closest(".modal").on("vi-picked", '[data-pick="person"]', (_e, user) => show(user));
			});
		},
		home(r, ctx) {
			vi.pickers().then((p) => {
				vi.modal({ title: __("Where does the eSIM for {0} live?", [r.display]), label: __("Save"),
					html: `<p class="vi-hint">${__("Pick the phone by its owner. Not recorded if nobody knows.")}</p>${vi.pick("home", home_options(p), r.home ? r.home.asset : "")}`,
					send: ($b) => {
						const home = vi.picked($b, "home");
						if (!home) { frappe.msgprint(__("Pick a phone or Not recorded.")); return false; }
						return vi.call("change_home", { line: r.number, phone: home });
					},
					done: () => ctx.refresh() });
			});
		},
		add(ctx, prefill = {}) {
			vi.pickers().then((p) => {
				const statuses = ["Active", "Blocked", "Off"].map((s) => ({ value: s, label: __(s) }));
				const d = vi.modal({ title: __("Add a number"), label: __("Add number"),
					html: `<label class="vi-field-label" for="vi-number">${__("Number")}</label>
						<input id="vi-number" class="vi-input" name="number" inputmode="tel" autocomplete="off" placeholder="+44 7404 991304">
						<span class="vi-field-label">${__("Used on")}</span>${vi.pick("phone", phone_options(p), prefill.phone || "")}
						<span class="vi-field-label">${__("Type")}</span>${vi.pick("type", [{ value: "eSIM", label: "eSIM" }, { value: "Physical SIM", label: __("Physical SIM") }], "eSIM")}
						<div class="vi-home-wrap"><span class="vi-field-label">${__("eSIM lives on")}</span>${vi.pick("home", home_options(p), "__none__")}</div>
						<span class="vi-field-label">${__("App")}</span>${vi.pick("app", p.apps.map((a) => ({ value: a, label: a })), "WhatsApp")}
						<span class="vi-field-label">${__("Status")}</span>${vi.pick("status", statuses, "Active")}
						<div class="vi-reason-wrap" hidden><label class="vi-field-label" for="vi-reason">${__("Why blocked?")}</label><input id="vi-reason" class="vi-input" name="reason"></div>`,
					send: ($b) => vi.call("add_number", { number: $b.find("[name=number]").val(), phone: vi.picked($b, "phone"),
						sim_type: vi.picked($b, "type"), home: vi.picked($b, "home"), app: vi.picked($b, "app"),
						status: vi.picked($b, "status"), reason: $b.find("[name=reason]").val() }),
					done: (res) => { frappe.show_alert({ message: esc(res.line.sentence), indicator: "green" }); ctx.refresh(); } });
				d.$body.on("vi-picked", '[data-pick="type"]', (_e, v) => d.$body.find(".vi-home-wrap").toggle(v === "eSIM"));
				d.$body.on("vi-picked", '[data-pick="status"]', (_e, v) => d.$body.find(".vi-reason-wrap").prop("hidden", v !== "Blocked"));
			});
		},
		offer_replace(r, ctx) {
			frappe.confirm(__("{0} is blocked. Replace it with a spare number now?", [r.display]), () => vi.actions.replace(r, ctx));
		},
		replace(r, ctx) {
			vi.call("spare_lines").then((spares) => {
				vi.modal({ title: __("Replace {0}", [r.display]), label: __("Replace"),
					html: `<p class="vi-hint">${__("The new number goes to the same person and phone; its apps move across and the old accounts are closed.")}</p>
						${spares.length ? `<span class="vi-field-label">${__("A spare from the store")}</span>${vi.pick("spare", spares.map((s) => ({ value: s.number, label: `${s.display} · ${s.sim_type}` })), "")}` : `<div class="vi-warn">${__("No spare Active numbers in the store.")}</div>`}
						<label class="vi-field-label" for="vi-new">${__("Or a new number")}</label><input id="vi-new" class="vi-input" name="number" inputmode="tel" placeholder="+44 …">`,
					send: ($b) => {
						const spare = vi.picked($b, "spare");
						const number = $b.find("[name=number]").val().trim();
						if (!spare && !number) { frappe.msgprint(__("Pick a spare or type a new number.")); return false; }
						return vi.call("replace_blocked", { line: r.number, spare: spare || null, number: spare ? null : number });
					},
					done: (res) => { frappe.show_alert({ message: esc(__("Replaced with {0}", [res.line.display])), indicator: "green" }); ctx.refresh(); } });
			});
		},
		history(type, name) {
			const panel = vi.side(__("History"));
			vi.call("history", { item_type: type, item: name }).then((h) => {
				panel.set_title(__("History of {0}", [h.title]));
				panel.$body.html(h.events.length ? `<div class="vi-card"><ul class="vi-timeline">${h.events.map((e) => `<li><span class="d">${esc(e.day)}</span><span>${esc(e.text)}</span></li>`).join("")}</ul></div>` : vi.empty(__("Nothing recorded yet.")));
			}, () => panel.close());
		},
		phone(anchor, asset, ctx) {
			vi.pickers().then((p) => {
				const ph = p.phones.find((x) => x.asset === asset) || { name: asset };
				vi.pop(anchor, [
					{ label: __("Transfer to…"), run: () => transfer() },
					{ label: __("Take out overnight"), run: () => run("Take out") },
					{ label: __("Check in"), run: () => run("Check in") },
					{ label: __("Send for repair"), run: () => repair() },
					{ label: __("Report lost"), danger: true, run: () => lost() },
					"-",
					{ label: __("History"), run: () => vi.actions.history("Inventory Asset", asset) },
				], ph.name);
				const done = (msg) => (r) => {
					frappe.show_alert({ message: esc(msg), indicator: "green" });
					if (r && r.slip) vi.offer_slip(r.slip);
					pickers = null;
					ctx.refresh();
				};
				const run = (action) => vi.call("phone_action", { asset, action }).then(done(__("{0}: done", [__(action)])));
				function transfer() {
					frappe.db.get_list("User", { filters: { enabled: 1, user_type: "System User" }, fields: ["name", "full_name"], limit: 500, order_by: "full_name asc" }).then((users) => {
						vi.modal({ title: __("Transfer {0}", [ph.name]), label: __("Transfer"),
							html: `<label class="vi-field-label" for="vi-to">${__("To whom?")}</label>
								<input id="vi-to" class="vi-input" list="vi-users" name="to" placeholder="${__("Start typing a name")}">
								<datalist id="vi-users">${users.map((u) => `<option value="${esc(u.full_name || u.name)}" data-user="${esc(u.name)}">`).join("")}</datalist>`,
							send: ($b) => {
								const typed = $b.find("[name=to]").val().trim();
								const u = users.find((x) => (x.full_name || x.name) === typed || x.name === typed);
								if (!u) { frappe.msgprint(__("Pick a person from the list.")); return false; }
								return vi.call("phone_action", { asset, action: "Transfer", to_user: u.name });
							},
							done: done(__("Transferred")) });
					});
				}
				function lost() {
					vi.modal({ title: __("Report {0} lost", [ph.name]), label: __("Report lost"),
						html: `<p>${__("IT and the managers are told at once, with a checklist (lock, block the SIMs, sign out apps).")}</p>
							<label class="vi-field-label" for="vi-what">${__("What happened?")}</label><textarea id="vi-what" class="vi-input" name="what"></textarea>`,
						send: ($b) => vi.call("phone_action", { asset, action: "Report lost", reason: $b.find("[name=what]").val() }),
						done: done(__("Reported lost")) });
				}
				function repair() {
					const d = new frappe.ui.Dialog({ title: __("Send {0} for repair", [ph.name]),
						fields: [{ fieldname: "repairer", fieldtype: "Link", options: "Inventory Supplier", label: __("Repairer"), reqd: 1 },
							{ fieldname: "fault", fieldtype: "Small Text", label: __("What is wrong?"), reqd: 1 }],
						primary_action_label: __("Send for repair"),
						primary_action(v) {
							d.disable_primary_action();
							vi.call("phone_action", { asset, action: "Send for repair", repairer: v.repairer, fault: v.fault })
								.then((r) => { d.hide(); done(__("Sent for repair"))(r); }, () => d.enable_primary_action());
						} });
					d.$wrapper.addClass("vi");
					d.show();
				}
			});
		},
		leaving(user, name, ctx) {
			const panel = vi.side(__("{0} is leaving", [name]));
			const load = (start) => vi.call("leaving", { user, start: start ? 1 : 0 }).then(render, () => panel.close());
			const section = (title, rows, render_row) => `<div class="vi-section-label">${esc(title)} (${rows.length})</div>
				${rows.length ? `<div class="vi-card"><ul class="vi-rows">${rows.map(render_row).join("")}</ul></div>` : `<div class="vi-good">${__("Done")}</div>`}`;
			function render(s) {
				panel.$body.html(`
					${s.done ? `<div class="vi-good">${__("Everything is sorted.")}</div>` : `<div class="vi-warn">${__("Work through the list. Complete is possible once every section says Done.")}</div>`}
					${section(__("Devices to return"), s.devices, (d) => `<li><span><b>${esc(d.name)}</b> <span class="vi-tag">${esc(d.tag)}</span></span><a class="vi-btn sm" href="/app/it-desk?item=${encodeURIComponent(d.asset)}">${__("Return on the IT Desk")}</a></li>`)}
					${section(__("Numbers they hold"), s.numbers, (r) => `<li><span><b>${esc(r.display)}</b> <span class="vi-muted">${esc(r.used_on_name || "")}</span></span><button type="button" class="vi-btn sm" data-leave-move="${esc(r.number)}">${__("Move")}</button></li>`)}
					${section(__("Company eSIMs on their personal phone"), s.esims, (r) => `<li><span><b>${esc(r.display)}</b> <span class="vi-muted">${esc(r.person_name ? __("used by {0}", [r.person_name]) : "")}</span></span><button type="button" class="vi-btn sm" data-leave-home="${esc(r.number)}">${__("Move eSIM")}</button></li>`)}
					${section(__("Accounts to sign out"), s.accounts, (a) => `<li><span><b>${esc(a.app)}</b> · ${esc(a.number)} <span class="vi-muted">${esc(__("on {0}", [a.phone]))}</span></span><button type="button" class="vi-btn sm" data-leave-signout="${esc(a.account)}">${__("Signed out")}</button></li>`)}
					<div class="vi-dialog-actions" style="margin-top:22px">
						<button type="button" class="vi-btn pri" data-leave-complete ${s.done ? "" : 'aria-disabled="true"'}>${__("Complete")}</button></div>`);
				const all = [...s.numbers, ...s.esims];
				const lctx = { ...ctx, refresh: () => { ctx.refresh && ctx.refresh(); load(false); } };
				panel.$body.off("click")
					.on("click", "[data-leave-move]", function () { vi.actions.move(all.find((r) => r.number === $(this).data("leave-move")), lctx); })
					.on("click", "[data-leave-home]", function () { vi.actions.home(all.find((r) => r.number === $(this).data("leave-home")), lctx); })
					.on("click", "[data-leave-signout]", function () { this.disabled = true; vi.call("sign_out", { account: $(this).data("leave-signout") }).then(() => load(false)); })
					.on("click", "[data-leave-complete]", function () {
						const btn = this;
						btn.disabled = true;
						vi.call("complete_leaving", { user }).then((st) => {
							frappe.show_alert({ message: esc(__("Leaving checklist complete")), indicator: "green" });
							if (st.can_disable) {
								frappe.confirm(__("Disable {0}'s account now?", [name]), () =>
									vi.call("disable_user", { user }).then(() => { frappe.show_alert({ message: esc(__("Account disabled")), indicator: "green" }); panel.close(); ctx.refresh && ctx.refresh(); }));
							}
							load(false);
						}, () => (btn.disabled = false));
					});
			}
			load(true);
		},
	};

	vi.slip_url = (args) => `/api/method/vertex_inventory.handover.handover_slip?${$.param(args)}`;
	vi.offer_slip = (movement) =>
		frappe.show_alert({ message: `${esc(__("Handed over."))} <a href="${vi.slip_url({ movement })}" target="_blank">${esc(__("Print the handover slip"))}</a>`, indicator: "green" }, 12);

	// One click handler for every page: chips, menus and buttons carry data-* attributes.
	vi.wire = function ($root, ctx) {
		$root.on("click", "[data-status]", function (e) {
			e.stopPropagation();
			vi.actions.status(this, vi.rows[$(this).data("status")], ctx);
		});
		$root.on("click", "[data-more]", function (e) {
			e.stopPropagation();
			vi.actions.more(this, vi.rows[$(this).data("more")], ctx);
		});
		$root.on("click", "[data-add-number]", function (e) {
			e.stopPropagation();
			vi.actions.add(ctx, { phone: $(this).data("add-number") || "" });
		});
		$root.on("click", "[data-phone-more]", function (e) {
			e.stopPropagation();
			vi.actions.phone(this, $(this).data("phone-more"), ctx);
		});
		$root.on("click", "[data-history]", function (e) {
			e.stopPropagation();
			vi.actions.history($(this).data("history-type"), $(this).data("history"));
		});
	};

	// ------------------------------------------------------------------ one person (panel or page)
	vi.person_html = function (d, opts = {}) {
		const ro = { can_act: d.can_act, me: frappe.session.user, self: !!opts.self };
		const own = (title) => title;
		const phones = d.phones.length ? d.phones.map((ph) => vi.phone_card({ ...ph, title: own(ph.title) }, ro)).join("") : vi.empty(__("No phones."));
		const rows = (items) => `<div class="vi-card"><ul class="vi-rows">${items.map((it) => `<li><span><b>${esc(it.title)}</b>
			${it.model && it.model !== it.title ? ` <span class="vi-muted">${esc(it.model)}</span>` : ""} <span class="vi-tag">· ${esc(it.tag)}</span>
			${it.missing ? `<div class="vi-small" style="color:var(--vi-red)">${esc(it.missing)}</div>` : ""}</span>
			<span class="vi-actions"><span class="vi-muted vi-small">${esc(__(it.condition || ""))}</span>
			${opts.self ? `<button type="button" class="vi-icon-btn" data-self-more="${esc(it.asset)}" aria-haspopup="menu" aria-label="${esc(__("More for {0}", [it.title]))}">${vi.ICONS.more}</button>` : ""}</span></li>`).join("")}</ul></div>`;
		const loose = d.loose.length ? `<section class="vi-phone"><div class="vi-phone-head"><div class="vi-phone-title">${__("Not on a phone yet")}</div></div>
			<ul class="vi-nums">${d.loose.map((r) => vi.num_row(r, ro)).join("")}</ul></section>` : "";
		return `
			${d.missing.length ? `<div class="vi-warn">${d.missing.map(esc).join("<br>")}</div>` : ""}
			<div class="vi-section-label">${__("Phones")} (${d.phones.length})</div>${phones}
			${loose ? `<div class="vi-section-label">${__("Numbers")}</div>${loose}` : ""}
			${d.laptops.length ? `<div class="vi-section-label">${__("Laptops")} (${d.laptops.length})</div>${rows(d.laptops)}` : ""}
			${d.other.length ? `<div class="vi-section-label">${__("Other items")} (${d.other.length})</div>${rows(d.other)}` : ""}
			${!d.phones.length && !d.laptops.length && !d.other.length && !d.loose.length ? vi.empty(__("Holds nothing.")) : ""}`;
	};

	vi.open_person = function (user, ctx) {
		const panel = vi.side(__("Loading…"));
		const load = () => vi.call("person", { user }).then((d) => {
			panel.set_title(d.name);
			panel.$actions.html(`
				${d.can_act ? `<button type="button" class="vi-btn sm" data-add-number="">${vi.ICONS.plus}${__("Add number")}</button>` : ""}
				<a class="vi-btn sm" href="${vi.slip_url({ user })}" target="_blank" rel="noopener">${vi.ICONS.print}${__("Slip")}</a>
				${d.can_act ? `<button type="button" class="vi-btn sm ghost" data-leaving>${__("Start leaving checklist")}</button>` : ""}`);
			panel.$body.html(`<div class="vi-sub" style="margin:-6px 0 6px">${esc(d.team_label || __("No team"))}</div>${vi.person_html(d)}`);
		}, () => panel.close());
		const pctx = { ...ctx, can_act: ctx.can_act, refresh: () => { ctx.refresh && ctx.refresh(); return load(); } };
		vi.wire(panel.$wrap, pctx);
		panel.$wrap.on("click", "[data-leaving]", () => vi.actions.leaving(user, panel.$wrap.find("h2").text(), pctx));
		load();
		return panel;
	};
})(vertex_inventory.vi);
