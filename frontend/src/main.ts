import "./app.css";

const targets = document.querySelectorAll<HTMLElement>("[data-island]");
if (targets.length) {
	import("./islands")
		.then(({ mountIslands }) => mountIslands(targets))
		.catch((error) => console.error("Failed to load islands", error));
}

const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

function emitToast(message: string, type = "error") {
	document.dispatchEvent(new CustomEvent("show-toast", { detail: { message, type } }));
}

// ── Native <dialog> modals loaded from server-rendered fragments ──────────
const modalContainer = document.getElementById("modal-container");

async function openModal(url: string, trigger?: Element | null) {
	if (!modalContainer) return;
	modalContainer.innerHTML = '<div class="fixed inset-0 z-40 grid place-items-center"><span class="modal-loading"><span class="app-spinner"></span></span></div>';
	try {
		const response = await fetch(url, {
			headers: { "X-Requested-With": "XMLHttpRequest", Accept: "text/html" },
			credentials: "same-origin"
		});
		const html = await response.text();
		if (!response.ok) throw new Error(String(response.status));
		modalContainer.innerHTML = html;
		const dialog = modalContainer.querySelector<HTMLDialogElement>("dialog");
		if (!dialog) {
			modalContainer.innerHTML = "";
			if (response.redirected) window.location.assign(response.url);
			return;
		}
		dialog.addEventListener("close", () => {
			if (modalContainer.contains(dialog)) modalContainer.innerHTML = "";
			trigger?.dispatchEvent(new CustomEvent("modal:closed"));
		});
		dialog.addEventListener("click", (event) => {
			if (event.target === dialog) dialog.close();
		});
		if (typeof dialog.showModal === "function") dialog.showModal();
		else dialog.setAttribute("open", "");
		const focusTarget = dialog.querySelector<HTMLElement>("[autofocus], input:not([type=hidden]), select, textarea, button");
		focusTarget?.focus({ preventScroll: true });
	} catch (error) {
		modalContainer.innerHTML = "";
		console.error("Failed to open modal", error);
		emitToast(document.documentElement.dataset.modalError || "Could not open dialog");
	}
}

document.addEventListener("click", (event) => {
	const target = event.target as Element | null;
	const opener = target?.closest<HTMLElement>("[data-modal-open]");
	if (opener) {
		event.preventDefault();
		const url = opener.dataset.modalOpen;
		if (url) void openModal(url, opener);
		return;
	}
	const closer = target?.closest<HTMLElement>("[data-modal-close]");
	if (closer) {
		event.preventDefault();
		closer.closest("dialog")?.close();
	}
});

// ── Native <details> menus close on outside click and Escape ──────────────
document.addEventListener("click", (event) => {
	for (const details of document.querySelectorAll<HTMLDetailsElement>("details[open]")) {
		if (!details.contains(event.target as Node)) details.open = false;
	}
});
document.addEventListener("keydown", (event) => {
	if (event.key !== "Escape") return;
	for (const details of document.querySelectorAll<HTMLDetailsElement>("details[open]")) {
		details.open = false;
		details.querySelector<HTMLElement>("summary")?.focus();
	}
});

// ── Tab groups (progressive: server renders every panel, first is visible) ─
function activateTab(group: HTMLElement, name: string) {
	const buttons = group.querySelectorAll<HTMLButtonElement>("[data-tab]");
	const panels = group.querySelectorAll<HTMLElement>("[data-tab-panel]");
	for (const button of buttons) {
		const selected = button.dataset.tab === name;
		button.setAttribute("aria-selected", String(selected));
		button.tabIndex = selected ? 0 : -1;
	}
	for (const panel of panels) {
		const selected = panel.dataset.tabPanel === name;
		panel.hidden = !selected;
	}
}

for (const group of document.querySelectorAll<HTMLElement>("[data-tabs]")) {
	const initial =
		group.querySelector<HTMLButtonElement>("[data-tab][aria-selected='true']")?.dataset.tab ||
		group.querySelector<HTMLButtonElement>("[data-tab]")?.dataset.tab;
	if (initial) activateTab(group, initial);
	group.addEventListener("click", (event) => {
		const button = (event.target as Element | null)?.closest<HTMLButtonElement>("[data-tab]");
		if (!button || !group.contains(button)) return;
		if (button.dataset.tab) activateTab(group, button.dataset.tab);
	});
	group.addEventListener("keydown", (event) => {
		if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
		const buttons = Array.from(group.querySelectorAll<HTMLButtonElement>("[data-tab]"));
		const current = buttons.indexOf(document.activeElement as HTMLButtonElement);
		if (current < 0) return;
		event.preventDefault();
		const next = buttons[(current + (event.key === "ArrowRight" ? 1 : -1) + buttons.length) % buttons.length];
		next?.focus();
		next?.click();
	});
}

// ── Gentle count-up for stat numbers ──────────────────────────────────────
function formatCount(value: number, raw: string) {
	return /^\d+$/.test(raw) ? String(Math.round(value)) : String(value);
}
const countNodes = document.querySelectorAll<HTMLElement>("[data-count-up]");
if (!reducedMotion && countNodes.length && typeof IntersectionObserver !== "undefined") {
	const countObserver = new IntersectionObserver(
		(entries) => {
			for (const entry of entries) {
				if (!entry.isIntersecting) continue;
				const node = entry.target as HTMLElement;
				countObserver.unobserve(node);
				const raw = node.dataset.countUp || node.textContent || "0";
				const target = Number.parseFloat(raw);
				if (!Number.isFinite(target) || target <= 0) continue;
				const start = performance.now();
				const duration = 720;
				const tick = (now: number) => {
					const progress = Math.min(1, (now - start) / duration);
					const eased = 1 - Math.pow(1 - progress, 3);
					node.textContent = formatCount(target * eased, raw);
					if (progress < 1) requestAnimationFrame(tick);
					else node.textContent = raw;
				};
				node.textContent = "0";
				requestAnimationFrame(tick);
			}
		},
		{ threshold: 0.35 }
	);
	for (const node of countNodes) countObserver.observe(node);
}

// ── Reveal on scroll (never hides content already in view) ────────────────
const revealNodes = Array.from(document.querySelectorAll<HTMLElement>("[data-reveal]"));
if (!reducedMotion && revealNodes.length && typeof IntersectionObserver !== "undefined") {
	const revealObserver = new IntersectionObserver(
		(entries) => {
			for (const entry of entries) {
				if (!entry.isIntersecting) continue;
				entry.target.classList.add("is-visible");
				revealObserver.unobserve(entry.target);
			}
		},
		{ rootMargin: "0px 0px -6% 0px", threshold: 0.06 }
	);
	revealNodes.forEach((node, index) => {
		const top = node.getBoundingClientRect().top;
		if (top < window.innerHeight * 0.94) return;
		node.style.setProperty("--reveal-i", String(Math.min(index, 6)));
		node.classList.add("is-pending");
		revealObserver.observe(node);
	});
}

// ── Sticky header shadow + reading progress ────────────────────────────────
const header = document.querySelector<HTMLElement>(".app-header, .site-header");
const progressBar = document.querySelector<HTMLElement>("#scroll-progress");
let ticking = false;
function updateScroll() {
	ticking = false;
	const y = window.scrollY || document.documentElement.scrollTop;
	if (header) header.classList.toggle("is-scrolled", y > 8);
	if (progressBar) {
		const max = document.documentElement.scrollHeight - window.innerHeight;
		const ratio = max > 0 ? Math.min(1, Math.max(0, y / max)) : 0;
		progressBar.style.transform = `scaleX(${ratio})`;
	}
}
window.addEventListener(
	"scroll",
	() => {
		if (ticking) return;
		ticking = true;
		requestAnimationFrame(updateScroll);
	},
	{ passive: true }
);
window.addEventListener("resize", updateScroll, { passive: true });
updateScroll();

// ── Safe delayed redirect event (internal relative paths only) ────────────
document.addEventListener("delayed-redirect", (event) => {
	const detail = (event as CustomEvent<{ url?: string; delay?: number }>).detail || {};
	let targetUrl = detail.url || "/dashboard";
	if (
		typeof targetUrl !== "string" ||
		!targetUrl.startsWith("/") ||
		targetUrl.startsWith("//") ||
		targetUrl.includes("://") ||
		targetUrl.includes("\\")
	) {
		targetUrl = "/dashboard";
	}
	const delay = Math.min(Math.max(Number(detail.delay) || 500, 0), 10000);
	window.setTimeout(() => window.location.assign(targetUrl), delay);
});

// ── DELETE forms: fetch, read X-Gyme-Redirect, then navigate ───────────────
function safeRedirect(target: string | null | undefined): string {
	if (!target || typeof target !== "string") return "/dashboard";
	if (!target.startsWith("/") || target.startsWith("//") || target.includes("://") || target.includes("\\")) {
		return "/dashboard";
	}
	return target;
}

document.addEventListener(
	"submit",
	(event) => {
		const form = event.target as HTMLFormElement | null;
		if (!form || form.id !== "delete-form") return;
		const url = form.dataset.deleteUrl;
		if (!url) return;
		event.preventDefault();
		event.stopPropagation();
		const button = form.querySelector<HTMLButtonElement>('button[type="submit"]');
		if (button) {
			button.disabled = true;
			button.classList.add("is-loading");
			button.setAttribute("aria-busy", "true");
		}
		fetch(url, {
			method: "DELETE",
			headers: { "X-Requested-With": "XMLHttpRequest" },
			credentials: "same-origin"
		})
			.then((response) => {
				if (!response.ok) throw new Error(String(response.status));
				if (response.redirected) {
					const redirected = new URL(response.url, window.location.origin);
					window.location.assign(redirected.pathname + redirected.search);
					return;
				}
				window.location.assign(safeRedirect(response.headers.get("X-Gyme-Redirect")));
			})
			.catch((error) => {
				console.error("Failed to delete", error);
				if (button) {
					button.disabled = false;
					button.classList.remove("is-loading");
					button.removeAttribute("aria-busy");
				}
				emitToast(
					document.documentElement.dataset.deleteError ||
						document.documentElement.dataset.modalError ||
						"Something went wrong. Please try again."
				);
			});
	},
	true
);

// ── Submit buttons get a gentle busy state ────────────────────────────────
document.addEventListener("submit", (event) => {
	const form = event.target as HTMLFormElement;
	if (!form || form.method.toLowerCase() !== "post") return;
	const submitter = (event as SubmitEvent).submitter as HTMLButtonElement | null;
	if (submitter && !submitter.disabled) {
		submitter.classList.add("is-loading");
		submitter.setAttribute("aria-busy", "true");
	}
});
window.addEventListener("pageshow", () => {
	for (const button of document.querySelectorAll<HTMLElement>(".is-loading")) {
		button.classList.remove("is-loading");
		button.removeAttribute("aria-busy");
	}
});
