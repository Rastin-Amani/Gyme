<script lang="ts">
	import CalendarDays from "@lucide/svelte/icons/calendar-days";

	let {
		name,
		label,
		placeholder,
		value = "",
		required = false,
		minYear = 1900,
		maxYear = 2100,
		labels
	}: {
		name: string;
		label: string;
		placeholder: string;
		value?: string;
		required?: boolean;
		minYear?: number;
		maxYear?: number;
		labels: { title: string; confirm: string; cancel: string; months: string[]; trigger: string };
	} = $props();

	const gridId = `dp-${Math.random().toString(36).slice(2)}`;
	let selected = $state(normalize(value));
	let dialogEl = $state<HTMLDialogElement | null>(null);

	function normalize(raw: string) {
		const match = String(raw || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
		return match ? `${match[1]}-${match[2]}-${match[3]}` : "";
	}
	function parts(iso: string) {
		const match = iso.match(/^(\d{4})-(\d{2})-(\d{2})$/);
		if (!match) return null;
		return { y: Number(match[1]), m: Number(match[2]), d: Number(match[3]) };
	}
	function dayCount(y: number, m: number) {
		return new Date(y, m, 0).getDate();
	}

	const current = parts(selected) || (() => {
		const now = new Date();
		return { y: now.getFullYear(), m: now.getMonth() + 1, d: now.getDate() };
	})();
	let year = $state(Math.min(maxYear, Math.max(minYear, current.y)));
	let month = $state(current.m);
	let day = $state(Math.min(current.d, dayCount(current.y, current.m)));
	const days = $derived(Array.from({ length: dayCount(year, month) }, (_, i) => i + 1));
	const preview = $derived(
		`${year}/${String(month).padStart(2, "0")}/${String(Math.min(day, dayCount(year, month))).padStart(2, "0")}`
	);
	const years = Array.from({ length: maxYear - minYear + 1 }, (_, i) => maxYear - i);

	function open() {
		if (dialogEl?.showModal) dialogEl.showModal();
	}
	function confirm() {
		const safeDay = Math.min(day, dayCount(year, month));
		selected = `${year}-${String(month).padStart(2, "0")}-${String(safeDay).padStart(2, "0")}`;
		dialogEl?.close();
	}
</script>

<div class="app-field">
	<span class="app-label">{label}</span>
	<button type="button" class="app-input date-trigger" class:is-placeholder={!selected} onclick={open} aria-label={`${labels.trigger}: ${label}`}>
		<CalendarDays class="size-4 text-muted-foreground" />
		<span class="tabular-nums">{selected ? selected.replaceAll("-", "/") : placeholder}</span>
	</button>
	<input type="hidden" {name} value={selected} />
</div>

<dialog class="date-dialog" bind:this={dialogEl} aria-label={labels.title}>
	<div class="date-dialog-panel">
		<h3 class="date-dialog-title">{labels.title}</h3>
		<div class="date-preview" dir="ltr">{preview}</div>
		<div class="date-grid" dir="ltr">
			<label class="app-field">
				<span class="sr-only">{labels.title}</span>
				<select class="app-select" bind:value={year}>
					{#each years as y (y)}
						<option value={y}>{y}</option>
					{/each}
				</select>
			</label>
			<label class="app-field">
				<span class="sr-only">{labels.title}</span>
				<select class="app-select" bind:value={month}>
					{#each labels.months as monthLabel, index (monthLabel)}
						<option value={index + 1}>{monthLabel}</option>
					{/each}
				</select>
			</label>
			<label class="app-field">
				<span class="sr-only">{labels.title}</span>
				<select class="app-select" bind:value={day}>
					{#each days as d (d)}
						<option value={d}>{d}</option>
					{/each}
				</select>
			</label>
		</div>
		<div class="date-actions">
			<button type="button" class="btn-gyme btn-gyme-primary" onclick={confirm}>{labels.confirm}</button>
			<button type="button" class="btn-gyme btn-gyme-ghost" onclick={() => dialogEl?.close()}>{labels.cancel}</button>
		</div>
	</div>
</dialog>
