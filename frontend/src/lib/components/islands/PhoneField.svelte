<script lang="ts">
	let {
		name,
		label,
		placeholder,
		value = "",
		required = false,
		codes,
		labels
	}: {
		name: string;
		label: string;
		placeholder: string;
		value?: string;
		required?: boolean;
		codes: string[];
		labels: { countryCode: string; phoneNumber: string };
	} = $props();

	function splitPhone(raw: string) {
		const text = String(raw || "").trim();
		if (!text.startsWith("+")) return { dial: "+1", national: text.replace(/\D/g, "") };
		const digits = text.slice(1).replace(/\D/g, "");
		let best = "+1";
		for (const code of codes) {
			const bare = code.slice(1);
			if (digits.startsWith(bare) && bare.length >= best.slice(1).length) best = code;
		}
		return { dial: best, national: digits.slice(best.slice(1).length) };
	}

	const initial = splitPhone(value);
	let dialCode = $state(initial.dial);
	let national = $state(initial.national);
	const phone = $derived(dialCode + national.replace(/\D/g, ""));
</script>

<div class="app-field">
	<span class="app-label">{label}</span>
	<div class="phone-field-row">
		<select
			class="app-select phone-dial"
			aria-label={labels.countryCode}
			bind:value={dialCode}
			required={required}
		>
			{#each codes as code (code)}
				<option value={code}>{code}</option>
			{/each}
		</select>
		<input
			type="tel"
			inputmode="numeric"
			autocomplete="tel-national"
			class="app-input phone-national"
			placeholder={placeholder}
			aria-label={labels.phoneNumber}
			required={required}
			value={national}
			oninput={(event) => {
				national = event.currentTarget.value.replace(/\D/g, "");
				event.currentTarget.value = national;
			}}
		/>
	</div>
	<input type="hidden" {name} value={phone} />
</div>
