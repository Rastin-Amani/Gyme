<script lang="ts">
	type ActivityOption = { value: string; label: string };
	type Labels = {
		height: string;
		weight: string;
		chest: string;
		waist: string;
		hips: string;
		arms: string;
		activityLevel: string;
		notes: string;
		notesPlaceholder: string;
		photos: string;
		photosHint: string;
		save: string;
		kg: string;
		kcalDay: string;
		bmi: string;
		bfp: string;
		lbm: string;
		fatMass: string;
		bmr: string;
		tdee: string;
		underweight: string;
		normal: string;
		overweight: string;
		obesity: string;
		essentialFat: string;
		athletic: string;
		fit: string;
		acceptable: string;
		removePhoto: string;
		remove: string;
		maxFiles: string;
		onlyTypes: string;
		fileTooLarge: string;
		activityOptions: ActivityOption[];
		statusPrefix: string;
	};

	let {
		action,
		gender = "male",
		birthdate = "",
		withPhotos = true,
		saveLabel,
		labels,
		initial = {}
	}: {
		action: string;
		gender?: string;
		birthdate?: string;
		withPhotos?: boolean;
		saveLabel?: string;
		labels: Labels;
		initial?: Record<string, string | number | null | undefined>;
	} = $props();

	const text = (value: unknown) => (value === null || value === undefined ? "" : String(value));
	let height = $state(text(initial.height));
	let weight = $state(text(initial.weight));
	let chest = $state(text(initial.chest));
	let waist = $state(text(initial.waist));
	let hip = $state(text(initial.hip));
	let arms = $state(text(initial.arms));
	let activity = $state("1.55");
	let notes = $state(text(initial.notes));

	let photos = $state<{ file: File; url: string }[]>([]);
	let photoError = $state("");
	let fileInput = $state<HTMLInputElement | null>(null);

	const MAX_FILES = 5;
	const MAX_BYTES = 5 * 1024 * 1024;
	const TYPES = ["image/jpeg", "image/png", "image/webp", "image/gif"];

	const age = $derived.by(() => {
		const match = String(birthdate || "").match(/^(\d{4})/);
		const year = match ? Number(match[1]) : NaN;
		return Number.isFinite(year) ? Math.max(15, new Date().getFullYear() - year) : 25;
	});

	const metrics = $derived.by(() => {
		const w = Number.parseFloat(weight);
		const h = Number.parseFloat(height);
		const safeActivity = Number.parseFloat(activity) || 1.55;
		if (!w || !h) {
			return {
				valid: false,
				bmi: 0,
				bfp: 0,
				bmr: 0,
				tdee: 0,
				lbm: 0,
				fatMass: 0,
				whr: 0,
				bmiKey: "underweight",
				bfpKey: "essentialFat",
				bmrRound: 0,
				tdeeRound: 0
			};
		}
		const heightM = h / 100;
		const bmi = Number((w / (heightM * heightM)).toFixed(1));
		const male = gender === "male";
		const bmr = male ? 10 * w + 6.25 * h - 5 * age + 5 : 10 * w + 6.25 * h - 5 * age - 161;
		const tdee = bmr * safeActivity;
		const bfp = Math.max(1.2 * bmi + 0.23 * age - (male ? 10.8 : 0) - 5.4, 0);
		const roundedBfp = Number(bfp.toFixed(1));
		const lbm = w - w * (roundedBfp / 100);
		const fatMass = w - lbm;
		const waistNum = Number.parseFloat(waist);
		const hipNum = Number.parseFloat(hip);
		const whr = waistNum && hipNum ? Number((waistNum / hipNum).toFixed(2)) : 0;
		const bmiKey = bmi < 18.5 ? "underweight" : bmi < 25 ? "normal" : bmi < 30 ? "overweight" : "obesity";
		const bfpKey = male
			? roundedBfp < 6
				? "essentialFat"
				: roundedBfp < 14
					? "athletic"
					: roundedBfp < 18
						? "fit"
						: roundedBfp < 25
							? "acceptable"
							: "obesity"
			: roundedBfp < 14
				? "essentialFat"
				: roundedBfp < 21
					? "athletic"
					: roundedBfp < 25
						? "fit"
						: roundedBfp < 32
							? "acceptable"
							: "obesity";
		return {
			valid: true,
			bmi,
			bfp: roundedBfp,
			bmr,
			tdee,
			lbm: Number(lbm.toFixed(1)),
			fatMass: Number(fatMass.toFixed(1)),
			whr,
			bmiKey,
			bfpKey,
			bmrRound: Math.round(bmr),
			tdeeRound: Math.round(tdee)
		};
	});

	const bmiLabel = $derived(labels[metrics.bmiKey as keyof Labels] as string);
	const bfpLabel = $derived(labels[metrics.bfpKey as keyof Labels] as string);
	const bmiTone = $derived(
		metrics.bmiKey === "underweight"
			? "tone-info"
			: metrics.bmiKey === "normal"
				? "tone-success"
				: metrics.bmiKey === "overweight"
					? "tone-warning"
					: "tone-error"
	);
	const bfpTone = $derived(
		metrics.bfpKey === "essentialFat"
			? "tone-info"
			: metrics.bfpKey === "athletic" || metrics.bfpKey === "fit"
				? "tone-success"
				: metrics.bfpKey === "acceptable"
					? "tone-warning"
					: "tone-error"
	);
	const gaugeDash = (value: number, max: number) => {
		const circumference = 2 * Math.PI * 24;
		const ratio = Math.max(0, Math.min(1, value / max));
		return { circumference, offset: circumference * (1 - ratio) };
	};
	const bmiGauge = $derived(gaugeDash(metrics.bmi, 40));
	const bfpGauge = $derived(gaugeDash(metrics.bfp, 100));

	function onFiles(event: Event) {
		const input = event.currentTarget as HTMLInputElement;
		const incoming = Array.from(input.files || []);
		input.value = "";
		if (!incoming.length) return;
		if (photos.length + incoming.length > MAX_FILES) {
			photoError = labels.maxFiles.replace("{0}", String(MAX_FILES)).replace("{1}", String(photos.length));
			return;
		}
		for (const file of incoming) {
			if (!TYPES.includes(file.type)) {
				photoError = labels.onlyTypes;
				return;
			}
			if (file.size > MAX_BYTES) {
				photoError = labels.fileTooLarge
					.replace("{0}", file.name)
					.replace("{1}", (file.size / 1024 / 1024).toFixed(1));
				return;
			}
		}
		photoError = "";
		photos = [...photos, ...incoming.map((file) => ({ file, url: URL.createObjectURL(file) }))];
	}

	function removePhoto(index: number) {
		const next = [...photos];
		const [removed] = next.splice(index, 1);
		if (removed) URL.revokeObjectURL(removed.url);
		photos = next;
		photoError = "";
	}

	function prepareFiles() {
		if (!withPhotos || !fileInput) return;
		const dt = new DataTransfer();
		for (const photo of photos) dt.items.add(photo.file);
		fileInput.files = dt.files;
	}
</script>

<form {action} method="post" enctype="multipart/form-data" class="app-form" onsubmit={prepareFiles}>
	<input type="hidden" name="bmi" value={metrics.valid ? metrics.bmi : ""} />
	<input type="hidden" name="bfp" value={metrics.valid ? metrics.bfp : ""} />
	<input type="hidden" name="bmr" value={metrics.valid ? metrics.bmrRound : ""} />
	<input type="hidden" name="tdee" value={metrics.valid ? metrics.tdeeRound : ""} />
	<input type="hidden" name="lbm" value={metrics.valid ? metrics.lbm : ""} />
	<input type="hidden" name="whr" value={metrics.valid ? metrics.whr : ""} />

	<div class="app-card">
		<div class="app-card-body">
			<div class="app-form-grid app-form-grid-2">
				<label class="app-field">
					<span class="app-label">{labels.height}</span>
					<input class="app-input tabular-nums" type="number" step="0.1" name="height" required bind:value={height} />
				</label>
				<label class="app-field">
					<span class="app-label">{labels.weight}</span>
					<input class="app-input tabular-nums" type="number" step="0.1" name="weight" required bind:value={weight} />
				</label>
				<label class="app-field">
					<span class="app-label">{labels.chest}</span>
					<input class="app-input tabular-nums" type="number" step="0.1" name="chest" bind:value={chest} />
				</label>
				<label class="app-field">
					<span class="app-label">{labels.waist}</span>
					<input class="app-input tabular-nums" type="number" step="0.1" name="waist" bind:value={waist} />
				</label>
				<label class="app-field">
					<span class="app-label">{labels.hips}</span>
					<input class="app-input tabular-nums" type="number" step="0.1" name="hip" bind:value={hip} />
				</label>
				<label class="app-field">
					<span class="app-label">{labels.arms}</span>
					<input class="app-input tabular-nums" type="number" step="0.1" name="arms" bind:value={arms} />
				</label>
				<label class="app-field app-field-span-2">
					<span class="app-label">{labels.activityLevel}</span>
					<select class="app-select" bind:value={activity}>
						{#each labels.activityOptions as option (option.value)}
							<option value={option.value}>{option.label}</option>
						{/each}
					</select>
				</label>
			</div>
		</div>
	</div>

	<div class="metric-grid" aria-live="polite">
		<div class="metric-card {bmiTone}">
			<span class="metric-card-label">{labels.bmi}</span>
			<div class="metric-ring-wrap">
				<svg class="metric-ring" viewBox="0 0 56 56" aria-hidden="true">
					<circle class="metric-ring-track" cx="28" cy="28" r="24" />
					<circle
						class="metric-ring-value"
						cx="28"
						cy="28"
						r="24"
						stroke-dasharray={bmiGauge.circumference}
						stroke-dashoffset={bmiGauge.offset}
					/>
				</svg>
				<span class="metric-ring-center">{metrics.valid ? metrics.bmi : "—"}</span>
			</div>
			<span class="metric-status">{metrics.valid ? bmiLabel : labels.statusPrefix}</span>
		</div>

		<div class="metric-card {bfpTone}">
			<span class="metric-card-label">{labels.bfp}</span>
			<div class="metric-ring-wrap">
				<svg class="metric-ring" viewBox="0 0 56 56" aria-hidden="true">
					<circle class="metric-ring-track" cx="28" cy="28" r="24" />
					<circle
						class="metric-ring-value"
						cx="28"
						cy="28"
						r="24"
						stroke-dasharray={bfpGauge.circumference}
						stroke-dashoffset={bfpGauge.offset}
					/>
				</svg>
				<span class="metric-ring-center">{metrics.valid ? `${metrics.bfp}%` : "—"}</span>
			</div>
			<span class="metric-status">{metrics.valid ? bfpLabel : labels.statusPrefix}</span>
		</div>

		<div class="metric-card">
			<span class="metric-card-label">{labels.lbm}</span>
			<span class="metric-number">{metrics.valid ? metrics.lbm : 0}</span>
			<span class="metric-unit">{labels.kg}</span>
		</div>
		<div class="metric-card">
			<span class="metric-card-label">{labels.fatMass}</span>
			<span class="metric-number tone-warning">{metrics.valid ? metrics.fatMass : 0}</span>
			<span class="metric-unit">{labels.kg}</span>
		</div>
		<div class="metric-card">
			<span class="metric-card-label">{labels.bmr}</span>
			<span class="metric-number">{metrics.valid ? metrics.bmrRound : 0}</span>
			<span class="metric-unit">{labels.kcalDay}</span>
		</div>
		<div class="metric-card">
			<span class="metric-card-label">{labels.tdee}</span>
			<span class="metric-number tone-success">{metrics.valid ? metrics.tdeeRound : 0}</span>
			<span class="metric-unit">{labels.kcalDay}</span>
		</div>
	</div>

	{#if withPhotos}
		<div class="app-card">
			<div class="app-card-body">
				<div>
					<div class="app-label">{labels.photos}</div>
					<p class="app-help">{labels.photosHint}</p>
				</div>
				<input
					class="app-file"
					type="file"
					name="progress_photos"
					accept="image/*"
					multiple
					bind:this={fileInput}
					onchange={onFiles}
					aria-label={labels.photos}
				/>
				{#if photoError}
					<p class="photo-validation" role="alert">{photoError}</p>
				{/if}
				{#if photos.length}
					<div class="photo-previews">
						{#each photos as photo, index (photo.url)}
							<div class="photo-preview">
								<img class="photo-preview-img" src={photo.url} alt={photo.file.name} />
								<button
									type="button"
									class="photo-remove"
									aria-label={`${labels.removePhoto}: ${photo.file.name}`}
									onclick={() => removePhoto(index)}
								>
									×
								</button>
							</div>
						{/each}
					</div>
				{/if}
			</div>
		</div>
	{/if}

	<label class="app-field">
		<span class="app-label">{labels.notes}</span>
		<textarea class="app-textarea" name="notes" placeholder={labels.notesPlaceholder} bind:value={notes}></textarea>
	</label>

	<button type="submit" class="btn-gyme btn-gyme-primary btn-gyme-block">
		{saveLabel || labels.save}
	</button>
</form>
