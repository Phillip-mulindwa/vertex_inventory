// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// Devices (/app/devices): search a number, person or phone; people cards; eSIM homes; how
// complete the records are. Built from the shared components in kit.js.

(function () {
	const vi = vertex_inventory.vi;
	const esc = vi.esc;

	vi.quality_html = (q, can_act) => {
		if (!q) return "";
		const fix = { home: __("Set eSIM phone"), note: __("Fix note"), add: __("Add number"), move: __("Put on a phone"), kit: __("Issue a kit") };
		const gaps = q.gaps.slice(0, 40);
		return `<div class="vi-card"><div class="vi-meter">
				<div class="vi-ring" style="--p:${q.percent}" role="img" aria-label="${esc(__("{0}% complete", [q.percent]))}"><span>${q.percent}%</span></div>
				<div><h3>${__("Records complete")}</h3><div class="vi-muted">${q.gaps.length ? esc(__("{0} to tidy up", [q.gaps.length])) : __("Nothing to tidy up.")}</div></div></div>
			${gaps.length ? `<ul class="vi-gaps">${gaps.map((g, i) => `<li><span><b>${esc(g.title)}</b><div class="vi-small vi-muted">${esc(g.detail || "")}</div></span>
				${can_act ? `<button type="button" class="vi-btn sm" data-fix="${i}">${esc(fix[g.fix] || __("Fix"))}</button>` : ""}</li>`).join("")}</ul>` : ""}
			${q.gaps.length > gaps.length ? `<div class="vi-muted vi-small" style="margin-top:8px">${esc(__("and {0} more", [q.gaps.length - gaps.length]))}</div>` : ""}</div>`;
	};

	// a gap's one-tap fix
	vi.fix_gap = (g, ctx) => {
		const row = (number) => vi.call("search", { q: number }).then((r) => r.numbers.find((x) => x.number === number));
		if (g.fix === "home") return row(g.line).then((r) => r && vi.actions.home(r, ctx));
		if (g.fix === "move") return row(g.line).then((r) => r && vi.actions.move(r, ctx));
		if (g.fix === "add") return vi.actions.add(ctx, { phone: g.asset });
		if (g.fix === "kit") return frappe.set_route("it-desk");
		if (g.fix === "note") {
			vi.modal({ title: g.title, label: __("Save note"),
				html: `<label class="vi-field-label" for="vi-note">${__("Note")}</label><textarea id="vi-note" class="vi-input" name="note">${esc(g.note || "")}</textarea>
					<p class="vi-hint">${__("Write what was found, or clear it.")}</p>`,
				send: ($b) => vi.call("save_note", { doctype: g.doctype, name: g.name, note: $b.find("[name=note]").val() }),
				done: () => ctx.refresh() });
		}
	};

	vertex_inventory.pages.devices = function (wrapper) {
		const shell = vi.shell(wrapper, "devices", __("Devices"), __("Who has which phone, and which numbers are on it"));
		const $body = shell.$body;
		let data = null;
		let filter = "all";
		let tab = "people";
		let timer = null;
		let last_q = "";

		$body.html(`
			<div class="vi-search" role="search">${vi.ICONS.search}
				<label class="sr-only" for="vi-q">${__("Search a number, person or phone")}</label>
				<input id="vi-q" type="search" autocomplete="off" placeholder="${__("Search a number, person or phone")}"></div>
			<div class="vi-results" aria-live="polite"></div>
			<div class="vi-tabs" role="tablist">
				<button type="button" role="tab" data-tab="people" aria-selected="true">${__("People")}</button>
				<button type="button" role="tab" data-tab="homes" aria-selected="false">${__("eSIM homes")}</button>
				<button type="button" role="tab" data-tab="quality" aria-selected="false">${__("Records")}</button>
			</div>
			<div class="vi-view">${vi.skeleton()}</div>`);
		const $q = $body.find("#vi-q");
		const $results = $body.find(".vi-results");
		const $view = $body.find(".vi-view");

		const ctx = { can_act: false, block_reasons: null, refresh: () => reload() };
		vi.wire($body, ctx);

		function reload() {
			const p = vi.call("home").then((d) => {
				data = d;
				ctx.can_act = d.can_act;
				ctx.block_reasons = d.block_reasons;
				shell.$actions.html(d.can_act ? `<button type="button" class="vi-btn pri" data-add-number="">${vi.ICONS.plus}${__("Add number")}</button>` : "");
				render();
			}, () => $view.html(vi.empty(__("Devices could not be loaded."))));
			if (last_q) run_search(last_q);
			return p;
		}

		function render() {
			if (tab === "homes") return render_homes();
			if (tab === "quality") return $view.html(vi.quality_html(data.quality, data.can_act) || vi.empty(__("Only IT and approvers see this.")));
			const people = data.people.filter((c) =>
				filter === "all" ? true : filter === "noteam" ? !c.team : filter === "blocked" ? c.blocked > 0 : filter === "missing" ? c.missing > 0 : `team:${c.team}` === filter);
			const legend = data.legend.length ? `<div class="vi-legend"><span>${__("eSIM phones")}:</span>${data.legend.map((l) => vi.home_chip({ name: __("{0}'s phone", [l.owner.split(" ")[0]]), colour: l.colour })).join("")}</div>` : "";
			$view.html(`
				<div class="vi-chips" role="group" aria-label="${__("Filter people")}" style="margin-bottom:14px">${data.filters.map((f) =>
					`<button type="button" class="vi-chip vi-filter" data-filter="${esc(f.key)}" aria-pressed="${f.key === filter}">${esc(f.label)}</button>`).join("")}</div>
				${legend}
				${people.length ? `<div class="vi-grid">${people.map(vi.person_card).join("")}</div>` : vi.empty(__("Nobody here."))}`);
		}

		function render_homes() {
			$view.html(vi.skeleton(3));
			vi.call("esim_homes").then((d) => {
				$view.html(d.homes.length ? `<div class="vi-two">${d.homes.map((h) => `<section class="vi-phone ${h.personal ? "personal" : ""}">
					<div class="vi-phone-head"><div class="vi-phone-title">${h.asset === "__none__" ? `<span class="vi-chip vi-cx">${__("Not recorded")}</span>` : vi.home_chip(h)} <small>${esc(vi.plural(h.count, "eSIM"))}</small></div></div>
					${h.warning ? `<div class="vi-note">${esc(h.warning)}</div>` : ""}
					${h.groups.map((g) => `<div class="vi-section-label" style="margin:10px 18px 4px">${esc(g.person)}</div>
						<ul class="vi-nums">${g.numbers.map((r) => vi.num_row(r, { can_act: d.can_act, me: frappe.session.user, show_phone: true })).join("")}</ul>`).join("")}
				</section>`).join("")}</div>` : vi.empty(__("No eSIMs recorded yet.")));
			});
		}

		function run_search(q) {
			last_q = q;
			if (q.length < 2) return $results.empty();
			vi.call("search", { q }).then((r) => {
				if (q !== last_q) return;
				const nums = r.numbers.map((n) => {
					vi.rows[n.number] = n;
					const can = data && data.can_act;
					return `<div class="vi-result"><div class="vi-sentence">${sentence_html(n)}</div>
						<div class="vi-actions">
							${can || n.can_block ? `<button type="button" class="vi-btn sm" data-quick="${esc(n.number)}">${n.status === "Blocked" ? __("Mark active") : __("Mark blocked")}</button>` : ""}
							${can ? `<button type="button" class="vi-btn sm" data-move="${esc(n.number)}">${__("Move")}</button>` : ""}
							<button type="button" class="vi-btn sm ghost" data-history-type="Phone Line" data-history="${esc(n.number)}">${__("History")}</button></div></div>`;
				});
				const people = r.people.map((p) => `<div class="vi-result vi-result-person" role="button" tabindex="0" data-person="${esc(p.user)}">
					<div class="vi-who"><div class="vi-av">${esc(vi.initials(p.name))}</div><div class="vi-name">${esc(p.name)}</div></div><span class="vi-muted">${__("Open")}</span></div>`);
				const phones = r.phones.map((ph) => `<div class="vi-result vi-result-person" role="button" tabindex="0" data-person="${esc(ph.user)}">
					<div><div class="vi-name">${vi.ICONS.phone} ${esc(ph.name)}</div><div class="vi-muted vi-small">${esc(ph.model)}</div></div><span class="vi-muted">${__("Open")}</span></div>`);
				const all = [...nums, ...people, ...phones];
				$results.html(all.length ? all.join("") : `<div class="vi-result"><span class="vi-muted">${esc(__("Nothing matches {0}.", [q]))}</span></div>`);
			});
		}
		function sentence_html(n) {
			const who = n.person ? __("is used by {0}", [`<b>${esc(n.person_first)}</b>`]) : __("is not given to anyone");
			const on = n.used_on ? ` ${__("on {0}", [`<b>${esc(n.used_on_name)}</b>`])}` : "";
			const home = n.esim ? ` · ${n.home ? `${__("eSIM lives on")} ${vi.home_chip(n.home)}` : vi.home_chip(null)}` : "";
			return `<b class="vi-n">${esc(n.display)}</b> ${who}${on}${home} · <span class="vi-status ${n.tone}">${esc(__(n.status))}</span>`;
		}

		$q.on("input", () => {
			clearTimeout(timer);
			timer = setTimeout(() => run_search($q.val().trim()), 250);
		});
		$body.on("click", "[data-filter]", function () { filter = $(this).data("filter"); render(); });
		$body.on("click", "[data-tab]", function () {
			tab = $(this).data("tab");
			$body.find("[data-tab]").attr("aria-selected", "false");
			$(this).attr("aria-selected", "true");
			render();
		});
		$body.on("click keydown", "[data-person]", function (e) {
			if (e.type === "keydown" && e.key !== "Enter" && e.key !== " ") return;
			e.preventDefault();
			vi.open_person($(this).data("person"), ctx);
		});
		$body.on("click", "[data-quick]", function () { vi.actions.quick(vi.rows[$(this).data("quick")], ctx); });
		$body.on("click", "[data-move]", function () { vi.actions.move(vi.rows[$(this).data("move")], ctx); });
		$body.on("click", "[data-fix]", function () { vi.fix_gap(data.quality.gaps[$(this).data("fix")], ctx); });
		shell.$actions.on("click", "[data-add-number]", () => vi.actions.add(ctx, {}));
		reload().then(() => {
			const person = frappe.utils.get_url_arg("person");
			if (person) vi.open_person(person, ctx);
		});
		setTimeout(() => $q.trigger("focus"), 100);
	};
})();
