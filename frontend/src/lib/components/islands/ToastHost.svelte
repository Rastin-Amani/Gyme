<script lang="ts">
	import { onMount } from "svelte";
	import CircleAlert from "@lucide/svelte/icons/circle-alert";
	import CircleCheck from "@lucide/svelte/icons/circle-check";
	import Info from "@lucide/svelte/icons/info";
	import TriangleAlert from "@lucide/svelte/icons/triangle-alert";
	import X from "@lucide/svelte/icons/x";

	type ToastType = "success" | "error" | "warning" | "info";
	type Toast = { id: number; message: string; type: ToastType; action?: string; duration?: number };

	let {
		flash = null,
		dismissLabel,
		reloadLabel = ""
	}: {
		flash?: { message?: string; type?: string; duration?: number; action?: string } | null;
		dismissLabel: string;
		reloadLabel?: string;
	} = $props();

	let toasts = $state<Toast[]>([]);
	let nextId = 0;
	const timers = new Map<number, ReturnType<typeof setTimeout>>();

	function dismiss(id: number) {
		const timer = timers.get(id);
		if (timer) clearTimeout(timer);
		timers.delete(id);
		toasts = toasts.filter((toast) => toast.id !== id);
	}

	function push(message: string, rawType?: string, action?: string, duration?: number) {
		if (!message) return;
		const type: ToastType =
			rawType === "success" || rawType === "error" || rawType === "warning" ? rawType : "info";
		const id = ++nextId;
		toasts = [...toasts.slice(-2), { id, message: String(message).slice(0, 500), type, action, duration }];
		if (action === "reload") return;
		const ms = Number(duration) > 0 ? Math.min(Math.max(Number(duration), 1500), 30000) : 4800;
		timers.set(
			id,
			setTimeout(() => dismiss(id), ms)
		);
	}

	function activate(toast: Toast) {
		if (toast.action === "reload") window.location.reload();
	}

	onMount(() => {
		if (flash?.message) push(flash.message, flash.type, flash.action, flash.duration);

		const handler = (event: Event) => {
			const detail = (event as CustomEvent<{ message?: string; type?: string; action?: string; duration?: number }>).detail;
			if (!detail?.message) return;
			push(detail.message, detail.type, detail.action, detail.duration);
		};
		document.addEventListener("show-toast", handler);
		(window as Window & { __gymeToastHost?: boolean }).__gymeToastHost = true;
		return () => {
			document.removeEventListener("show-toast", handler);
			for (const timer of timers.values()) clearTimeout(timer);
		};
	});
</script>

<div class="fixed top-5 end-5 z-[70] flex flex-col gap-2" aria-live="polite" aria-atomic="false">
	{#each toasts as toast (toast.id)}
		<div
			class="toast-item"
			class:is-clickable={toast.action === "reload"}
			data-type={toast.type}
			role="status"
			onclick={() => activate(toast)}
		>
			<span class="toast-icon" aria-hidden="true">
				{#if toast.type === "success"}
					<CircleCheck class="size-3.5" strokeWidth={2.4} />
				{:else if toast.type === "error"}
					<CircleAlert class="size-3.5" strokeWidth={2.4} />
				{:else if toast.type === "warning"}
					<TriangleAlert class="size-3.5" strokeWidth={2.4} />
				{:else}
					<Info class="size-3.5" strokeWidth={2.4} />
				{/if}
			</span>
			<p class="flex-1 pt-0.5">
				{toast.message}
				{#if toast.action === "reload" && reloadLabel}
					<span class="ms-1 underline underline-offset-2">{reloadLabel}</span>
				{/if}
			</p>
			<button
				type="button"
				class="-me-1 -mt-0.5 rounded-md p-1 text-muted-foreground transition-colors hover:bg-muted hover:text-foreground"
				aria-label={dismissLabel}
				onclick={(event) => {
					event.stopPropagation();
					dismiss(toast.id);
				}}
			>
				<X class="size-3.5" />
			</button>
		</div>
	{/each}
</div>
