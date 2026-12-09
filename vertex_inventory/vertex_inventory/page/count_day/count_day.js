// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// Count Day (managers): four files in order. For each: download the template, upload the filled
// file, run the dry run (every error per row), and import only when the dry run is clean.

frappe.pages["count-day"].on_page_load = function (wrapper) {
	const ui = vertex_inventory.ui;
	const esc = ui.esc;
	const { $root } = ui.page(wrapper, __("Count Day"));
	const M = "vertex_inventory.count_day.";
	const files = {};
	const clean = {};

	ui.call(M + "templates").then((kinds) => {
		$root.html(`<div class="vxi-card"><p>${__("Do the four files in order. Each file is checked first (dry run) and imported only when every row is right. A file is imported completely or not at all.")}</p></div>
			${kinds.map((k) => `<div class="vxi-card" data-kind="${k.kind}">
				<h3>${esc(k.label)}</h3>
				<p class="vxi-muted">${esc(k.help)}</p>
				<p class="vxi-muted">${__("Columns")}: ${k.columns.map((c) => (k.required.includes(c) ? `<b>${esc(c)}</b>` : esc(c))).join(", ")}</p>
				<div class="vxi-actions">
					<a class="vxi-btn" href="/api/method/${M}download_template?kind=${k.kind}">${__("Download template")}</a>
					<button class="vxi-btn vxi-upload">${__("Upload file")}</button>
					<button class="vxi-btn vxi-dry" disabled>${__("Dry run")}</button>
					<button class="vxi-btn primary vxi-import" disabled>${__("Import")}</button>
					<span class="vxi-muted vxi-file"></span>
				</div>
				<div class="vxi-result" style="margin-top:10px"></div>
			</div>`).join("")}`);
	});

	const card = (el) => $(el).closest("[data-kind]");
	const show = ($card, r) => {
		const kind = $card.data("kind");
		clean[kind] = r.ok && !r.kept;
		$card.find(".vxi-import").prop("disabled", !clean[kind]);
		if (r.kept) {
			$card.find(".vxi-result").html(`<p class="text-success">${__("Imported {0} rows.", [r.rows])}</p>`);
			$card.find(".vxi-import, .vxi-dry").prop("disabled", true);
			return;
		}
		$card.find(".vxi-result").html(r.ok
			? `<p class="text-success">${__("All {0} rows are fine. You can import.", [r.rows])}</p>`
			: `<p class="text-danger">${r.message ? esc(r.message) + " " : ""}${__("{0} of {1} rows need fixing:", [r.errors.length, r.rows])}</p>
				<div class="vxi-scroll"><table class="vxi-table"><tr><th>${__("Row")}</th><th>${__("Problem")}</th></tr>
				${r.errors.map((e) => `<tr><td>${e.line}</td><td>${esc(e.error)}</td></tr>`).join("")}</table></div>`);
	};
	$root.on("click", ".vxi-upload", function () {
		const $card = card(this);
		new frappe.ui.FileUploader({
			allow_multiple: false,
			make_attachments_public: false,
			restrictions: { allowed_file_types: [".csv"] },
			on_success(file) {
				files[$card.data("kind")] = file.file_url;
				clean[$card.data("kind")] = false;
				$card.find(".vxi-file").text(file.file_name);
				$card.find(".vxi-dry").prop("disabled", false);
				$card.find(".vxi-import").prop("disabled", true);
				$card.find(".vxi-result").empty();
			},
		});
	});
	$root.on("click", ".vxi-dry", function () {
		const $card = card(this);
		const $btn = $(this).prop("disabled", true);
		ui.call(M + "dry_run", { kind: $card.data("kind"), file_url: files[$card.data("kind")] },
			{ freeze: true, freeze_message: __("Checking every row…") }).then((r) => show($card, r)).finally(() => $btn.prop("disabled", false));
	});
	$root.on("click", ".vxi-import", function () {
		const $card = card(this);
		const $btn = $(this);
		frappe.confirm(__("Import this file now?"), () => {
			$btn.prop("disabled", true);
			ui.call(M + "import_file", { kind: $card.data("kind"), file_url: files[$card.data("kind")] },
				{ freeze: true, freeze_message: __("Importing…") }).then((r) => show($card, r), () => $btn.prop("disabled", false));
		});
	});
};
