<script lang="ts">
	import Eye from "@lucide/svelte/icons/eye";
	import EyeOff from "@lucide/svelte/icons/eye-off";

	let {
		name,
		label,
		placeholder = "",
		autocomplete = "current-password",
		required = false,
		minlength,
		showLabel,
		hideLabel,
		value = ""
	}: {
		name: string;
		label: string;
		placeholder?: string;
		autocomplete?: "current-password" | "new-password" | "off";
		required?: boolean;
		minlength?: number;
		showLabel: string;
		hideLabel: string;
		value?: string;
	} = $props();

	let visible = $state(false);
</script>

<div class="app-field">
	<label class="app-label" for={`password-${name}`}>{label}</label>
	<div class="app-input-wrap">
		<input
			id={`password-${name}`}
			{name}
			{placeholder}
			{autocomplete}
			{required}
			{minlength}
			{value}
			type={visible ? "text" : "password"}
			class="app-input"
		/>
		<button
			type="button"
			class="app-input-affix"
			aria-label={visible ? hideLabel : showLabel}
			aria-pressed={visible}
			onclick={() => (visible = !visible)}
		>
			{#if visible}
				<EyeOff class="size-4" />
			{:else}
				<Eye class="size-4" />
			{/if}
		</button>
	</div>
</div>
