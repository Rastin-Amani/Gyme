import { mount, type Component } from "svelte";
import DatePicker from "$lib/components/islands/DatePicker.svelte";
import PasswordField from "$lib/components/islands/PasswordField.svelte";
import PhoneField from "$lib/components/islands/PhoneField.svelte";
import ProgressLogForm from "$lib/components/islands/ProgressLogForm.svelte";
import ToastHost from "$lib/components/islands/ToastHost.svelte";

const islands: Record<string, Component<any, any, any>> = {
	"toast-host": ToastHost,
	"phone-field": PhoneField,
	"date-picker": DatePicker,
	"password-field": PasswordField,
	"progress-log-form": ProgressLogForm
};

export function mountIslands(targets: NodeListOf<HTMLElement>) {
	for (const target of targets) {
		const name = target.dataset.island || "";
		const component = islands[name];
		if (!component) continue;
		let props: Record<string, unknown> = {};
		try {
			props = JSON.parse(target.dataset.props || "{}");
		} catch {
			/* A malformed payload must never take the page down. */
		}
		try {
			mount(component, { target, props });
		} catch (error) {
			console.error(`Failed to mount island "${name}"`, error);
		}
	}
}
