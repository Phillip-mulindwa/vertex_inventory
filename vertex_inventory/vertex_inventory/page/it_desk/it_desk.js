// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// IT Desk: one big "Scan or search" box (typed, USB scanner or phone camera). A match shows the
// item card with the actions its state allows; each opens a short dialog and makes the movement
// through vertex_inventory.screens.act. Side panels: free stock and everything waiting for IT.

frappe.pages["it-desk"].on_page_load = function (wrapper) {
	const ui = vertex_inventory.ui;
	const esc = ui.esc;
	const { page, $root } = ui.page(wrapper, __("IT Desk"));
	page.set_secondary_action(__("Issue a kit"), () => kit_dialog());

	$root.html(`
		<div class="vxi-card">
			<form class="vxi-scan" autocomplete="off">
				<input type="search" name="code" placeholder="${__("Scan or search: tag, label, IMEI, serial or phone number")}" autofocus>
				<button type="button" class="vxi-btn big vxi-camera" title="${__("Scan with camera")}">${frappe.utils.icon("scan", "md")}</button>
				<button type="submit" class="vxi-btn big primary">${__("Find")}</button>
			</form>
			<div class="vxi-hits"></div>
		</div>
		<div class="vxi-grid">
			<div class="vxi-main"><div class="vxi-card vxi-empty">${__("Scan a sticker or type a code to start.")}</div></div>
			<div class="vxi-side"></div>
		</div>`);
	const $input = $root.find("input[name=code]");
	const $main = $root.find(".vxi-main");
	const $side = $root.find(".vxi-side");
	const $hits = $root.find(".vxi-hits");
	let current = null;
	let panels = null;

	const show = (card) => {
		current = card;
		$hits.empty();
		const sim_row = (s) => `<li><span>${ui.link("Phone Line", s.name)} · ${esc(s.in_slot || "")}${s.network ? ` · ${esc(s.network)}` : ""}
			<span class="vxi-muted">· ${esc(s.holder_name || "")}</span></span>${ui.pill(s.status)}</li>`;
		const sims = card.sims.length ? ui.list(card.sims, sim_row) : "";
		const esims = card.esims && card.esims.length ? ui.list(card.esims, sim_row) : "";
		const accounts = ui.list(card.accounts, (a) => `<li><span><b>${esc(a.line)}</b> · ${esc(a.app)}${a.profile_name ? ` · ${esc(a.profile_name)}` : ""}
			${a.running_on ? `<div class="vxi-muted vxi-small">${__("Running on")} ${esc(a.running_on_text || a.running_on)}</div>` : ""}
			${a.activated_using ? `<div class="vxi-muted vxi-small">${__("Activated using")} ${esc(a.activated_using)}</div>` : ""}</span>${ui.pill(a.status)}</li>`, __("No accounts."));
		const history = ui.list(card.history, (h) => `<li><span>${ui.link("Inventory Movement", h.name, __(h.movement_type))}</span>
			<span class="vxi-muted">${esc(ui.when(h.posting_datetime))}</span></li>`, __("No movements yet."));
		const extra = card.item_type === "Inventory Asset"
			? `<dt>${__("Location")}</dt><dd>${esc(card.location || "")}</dd><dt>${__("Condition")}</dt><dd>${esc(card.condition || "")}</dd>
				${card.out_overnight ? `<dt>${__("Out")}</dt><dd>${ui.pill(card.out_overdue ? "Overdue" : "Taken out")}</dd>` : ""}`
			: `<dt>${__("Used by")}</dt><dd>${esc(card.summary.used_by)}</dd>
				<dt>${__("Registered under")}</dt><dd>${esc(card.summary.registered_under || __("Not recorded"))}</dd>
				<dt>${__("SIM type")}</dt><dd>${esc(__(card.summary.sim_type))}</dd>
				<dt>${__("SIM is")}</dt><dd>${esc(card.summary.sim_where)}</dd>
				<dt>${__("Activated using")}</dt><dd>${esc(card.summary.activated_using.join(", ") || __("Not recorded"))}</dd>
				<dt>${__("Last top-up")}</dt><dd>${esc(card.last_top_up ? frappe.datetime.str_to_user(card.last_top_up) : __("Never"))}</dd>`;
		$main.html(`
			<div class="vxi-card">
				<div style="display:flex;justify-content:space-between;gap:8px;align-items:start;flex-wrap:wrap">
					<div><h2>${ui.link(card.item_type, card.name)}${card.label ? ` <span class="vxi-label">${esc(card.label)}</span>` : ""}</h2>
						<div class="vxi-muted">${esc(card.title || "")}${card.byod ? ` · ${esc(__("{0}'s own phone (BYOD)", [card.byod_owner || ""]))}` : ""}</div></div>
					${ui.pill(card.status)}
				</div>
				<dl class="vxi-kv" style="margin-top:12px">
					<dt>${__("Holder")}</dt><dd>${card.holder_type === "Store" ? __("Store") : esc(card.holder_name || card.team_label || "")}</dd>
					<dt>${__("Team")}</dt><dd>${esc(card.team_label || "")}</dd>
					${extra}
				</dl>
				<div class="vxi-actions">${card.actions.map((a, i) =>
					`<button class="vxi-btn ${/lost|Retire/.test(a.type) ? "danger" : ""}" data-action="${i}">${esc(a.label || __(a.type))}</button>`).join("") ||
					`<span class="vxi-muted">${__("No actions in this state.")}</span>`}</div>
			</div>
			${card.item_type === "Inventory Asset" ? `<div class="vxi-card"><h3>${__("SIMs inside")}</h3>${sims || `<div class="vxi-empty">${__("None.")}</div>`}
				<h3 style="margin-top:14px">${__("eSIMs installed here ({0})", [(card.esims || []).length])}</h3>${esims || `<div class="vxi-empty">${__("None.")}</div>`}</div>` : ""}
			<div class="vxi-card"><h3>${__("Accounts")}</h3>${accounts}</div>
			<div class="vxi-card"><h3>${__("Last movements")}</h3>${history}</div>`);
	};
	const refresh = () => {
		load_panels();
		if (current) ui.call("item_card", { item_type: current.item_type, name: current.name }).then(show);
	};
	$main.on("click", "[data-action]", function () {
		ui.action_dialog(current, current.actions[$(this).data("action")], refresh);
	});

	const find = (code) => {
		code = ui.code_from_scan(code);
		if (!code) return;
		ui.call("lookup", { code }).then((card) => {
			if (card.not_found) {
				current = null;
				$main.html(`<div class="vxi-card vxi-empty">${esc(card.message)}</div>`);
				return $input.trigger("select");
			}
			show(card);
			$input.val("").trigger("focus");
		});
	};
	$root.find("form").on("submit", (e) => {
		e.preventDefault();
		find($input.val());
	});
	$root.find(".vxi-camera").on("click", () => ui.camera(find));
	$input.on("input", frappe.utils.debounce(() => {
		const text = $input.val().trim();
		if (text.length < 3) return $hits.empty();
		ui.call("search", { text }).then((hits) => {
			$hits.html(hits.length ? ui.list(hits, (h, i) => `<li><a href="#" data-hit="${i}">${esc(h.label)}</a></li>`) : "");
			$hits.data("hits", hits);
		});
	}, 300));
	$hits.on("click", "[data-hit]", function (e) {
		e.preventDefault();
		const h = $hits.data("hits")[$(this).data("hit")];
		ui.call("item_card", { item_type: h.item_type, name: h.name }).then(show);
	});

	function load_panels() {
		ui.call("desk_panels").then((p) => {
			panels = p;
			const t = p.todos;
			const section = (title, rows, render) => `<h3 style="margin-top:14px">${esc(title)} <span class="vxi-muted">${rows.length}</span></h3>
				${ui.list(rows, render, __("None."))}`;
			$side.html(`
				<div class="vxi-card"><h3>${__("Free stock")}</h3>
					${ui.list(p.free, (r) => `<li><span>${esc(r.category)}</span><b>${r.qty}</b></li>`, __("Nothing in store."))}
					${p.bulk.length ? ui.list(p.bulk, (r) => `<li><span>${esc(r.category)}</span>
						<b class="${r.reorder_level && r.qty < r.reorder_level ? "text-danger" : ""}">${r.qty} ${esc(r.unit || "")}</b></li>`) : ""}
				</div>
				<div class="vxi-card"><h3>${__("To do")}</h3>
					${section(__("Handovers not acknowledged"), t.unacknowledged, (m) => `<li>${ui.link("Inventory Movement", m.name)} <span class="vxi-muted">${esc(m.to_user_name || m.to_user)} · ${esc(ui.when(m.posting_datetime))}</span></li>`)}
					${section(__("Overdue take-outs"), t.overdue_takeouts, (a) => `<li><a href="#" data-open="${esc(a.name)}">${esc(a.name)}</a> <span class="vxi-muted">${esc(a.holder_name || "")}</span></li>`)}
					${section(__("Overdue repairs"), t.overdue_repairs, (j) => `<li>${ui.link("Repair Job", j.name)} <span class="vxi-muted">${esc(j.asset)} · ${esc(j.expected_return)}</span></li>`)}
					${section(__("Needs check"), t.needs_check, (a) => `<li><a href="#" data-open="${esc(a.name)}">${esc(a.name)}</a> <span class="vxi-muted">${esc(a.category)}</span></li>`)}
					${section(__("Approved, ready to submit"), t.approved, (d, i) => `<li>${ui.approval_html(d)}
						<button class="vxi-btn primary" data-submit="${i}">${__("Submit")}</button></li>`)}
					${section(__("Waiting for approval"), t.approvals, (d) => `<li>${ui.approval_html(d)}</li>`)}
					${section(__("Open counts"), t.open_counts, (c) => `<li>${ui.link("Stock Count", c.name)} <span class="vxi-muted">${esc(__(c.count_type))} ${esc(c.team || "")}</span></li>`)}
					${section(__("IT to-dos"), t.it_todos, (d) => `<li>${ui.link("ToDo", d.name, frappe.utils.html2text(d.description || "").slice(0, 90))}</li>`)}
				</div>`);
		});
	}
	$side.on("click", "[data-submit]", function () {
		const d = panels.todos.approved[$(this).data("submit")];
		const btn = this;
		frappe.confirm(__("Submit {0} now?", [esc(`${d.label} · ${d.name}`)]), () => {
			btn.disabled = true;
			ui.call("submit_draft", { doctype: d.doctype, name: d.name }).then(() => {
				ui.toast(__("{0} submitted.", [d.name]));
				refresh();
			}, () => (btn.disabled = false));
		});
	});
	$side.on("click", "[data-open]", function (e) {
		e.preventDefault();
		find($(this).data("open"));
	});

	function kit_dialog() {
		ui.call("kits").then((kits) => {
			let movement = null;
			const d = ui.dialog({
				title: __("Issue a kit"),
				fields: [
					{ fieldname: "user", fieldtype: "Link", options: "User", label: __("Person"), reqd: 1, only_select: 1,
						change: () => { movement = null; d.get_primary_btn().text(__("Prepare")); } },
					{ fieldname: "kit", fieldtype: "Select", label: __("Kit"), reqd: 1, options: kits.map((k) => k.name).join("\n"),
						change: () => { movement = null; d.get_primary_btn().text(__("Prepare")); } },
					{ fieldname: "result", fieldtype: "HTML" },
				],
				label: __("Prepare"),
				// first click prepares the draft and keeps the dialog open; the second issues it
				send: (v) => {
					if (movement) return ui.call("submit_draft", { movement });
					return ui.call("vertex_inventory.vertex_inventory.doctype.inventory_movement.inventory_movement.make_kit_issue",
						{ user: v.user, kit_template: v.kit }).then((r) => {
						movement = r.movement;
						const items = r.movement ? `<p>${__("Draft {0} is ready: {1}.", [ui.link("Inventory Movement", r.movement), ui.items(r.count)])}</p>` : `<p>${__("Nothing free to issue.")}</p>`;
						const gaps = r.shortfalls.length ? `<p class="text-danger">${r.shortfalls.map((s) => esc(s.message)).join("<br>")}</p>` : "";
						d.fields_dict.result.$wrapper.html(items + gaps);
						if (r.movement) d.get_primary_btn().text(__("Issue now"));
						return false;
					});
				},
				done: () => {
					ui.toast(__("Kit issued ({0}).", [movement]));
					refresh();
				},
			});
		});
	}
	load_panels();
	$input.trigger("focus");
	// opened from Devices ("Return on the IT Desk"): show that item straight away
	const item = frappe.utils.get_url_arg("item");
	if (item) $input.val(item).closest("form").trigger("submit");
};
