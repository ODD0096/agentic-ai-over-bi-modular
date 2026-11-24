'use client';

/* A process step's form, drawn from the template's JSON Schema with rjsf (ADR-WORK-005). The browser checks it for
   convenience with the server's own rule set (formValidator.ts: no code compiled at run time, which the content
   security policy forbids); the API checks the same schema again on submit, so nothing the browser accepts can bypass
   a rule. The fields keep the order of the module's file (x-order: the database does not keep key order). */

import Form from '@rjsf/core';
import type { RJSFSchema, UiSchema } from '@rjsf/utils';
import { useMemo, useState } from 'react';
import { subsetValidator } from './formValidator';
import styles from './work.module.css';

function uiFor(schema: RJSFSchema): UiSchema {
	const ui: UiSchema = {};
	const order = (schema as { 'x-order'?: string[] })['x-order'];
	if (Array.isArray(order) && order.length) ui['ui:order'] = [...order, '*'];
	for (const [k, v] of Object.entries((schema.properties ?? {}) as Record<string, RJSFSchema>)) {
		if (v && typeof v === 'object' && v.format === 'textarea')
			ui[k] = { 'ui:widget': 'textarea' };
	}
	return ui;
}

function clean(schema: RJSFSchema): RJSFSchema {
	// "textarea" is a widget hint here, not a JSON Schema format the validator knows
	const props = Object.fromEntries(
		Object.entries((schema.properties ?? {}) as Record<string, RJSFSchema>).map(([k, v]) => [
			k,
			v && typeof v === 'object' && v.format === 'textarea' ? { ...v, format: undefined } : v,
		]),
	);
	const rest = { ...(schema as RJSFSchema & { 'x-order'?: string[] }) };
	delete rest['x-order'];
	return { ...rest, properties: props };
}

export function StepForm({
	schema,
	busy,
	submitLabel,
	onSubmit,
	initial,
}: {
	schema: Record<string, unknown>;
	busy?: boolean;
	submitLabel: string;
	onSubmit: (data: Record<string, unknown>) => void;
	initial?: Record<string, unknown>;
}) {
	const s = useMemo(() => clean(schema as RJSFSchema), [schema]);
	const ui = useMemo(() => uiFor(schema as RJSFSchema), [schema]);
	const [data, setData] = useState<Record<string, unknown>>(initial ?? {});
	return (
		<div className={styles.form}>
			<Form
				schema={s}
				uiSchema={ui}
				validator={subsetValidator}
				formData={data}
				onChange={(e) => setData((e.formData ?? {}) as Record<string, unknown>)}
				onSubmit={(e) => onSubmit((e.formData ?? {}) as Record<string, unknown>)}
				showErrorList={false}
				noHtml5Validate
				liveValidate={false}
			>
				<button type="submit" className={styles.primary} disabled={busy}>
					{submitLabel}
				</button>
			</Form>
		</div>
	);
}
