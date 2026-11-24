/* The step forms' validator in the browser: the same JSON Schema subset the server checks (work/forms.py), written
   out by hand. rjsf's Ajv validator compiles each schema into code at run time, which the app's content security
   policy (no eval) refuses; this one compiles nothing. The server checks the form again on submit either way. */

import {
	toErrorList,
	type ErrorSchema,
	type RJSFSchema,
	type RJSFValidationError,
	type ValidationData,
	type ValidatorType,
} from '@rjsf/utils';

type Problem = { property: string; message: string; name: string };

function check(
	schema: RJSFSchema,
	value: unknown,
	path: string,
	label: string,
	out: Problem[],
): void {
	const t = schema.type;
	if (value === undefined || value === null || value === '') return;
	if (t === 'object') {
		if (typeof value !== 'object' || Array.isArray(value)) {
			out.push({ property: path, message: 'must be an object', name: 'type' });
			return;
		}
		const props = (schema.properties ?? {}) as Record<string, RJSFSchema>;
		const v = value as Record<string, unknown>;
		for (const r of schema.required ?? []) {
			const x = v[r];
			if (x === undefined || x === null || (typeof x === 'string' && !x.trim()))
				out.push({ property: `${path}.${r}`, message: 'is required', name: 'required' });
		}
		for (const [k, sub] of Object.entries(props))
			check(sub, v[k], `${path}.${k}`, sub.title ?? k, out);
		return;
	}
	if (t === 'string') {
		if (typeof value !== 'string')
			return void out.push({ property: path, message: 'must be text', name: 'type' });
		if (schema.minLength !== undefined && value.trim().length < schema.minLength)
			out.push({
				property: path,
				message: `needs at least ${schema.minLength} characters`,
				name: 'minLength',
			});
		if (schema.maxLength !== undefined && value.length > schema.maxLength)
			out.push({
				property: path,
				message: `takes at most ${schema.maxLength} characters`,
				name: 'maxLength',
			});
		if (schema.pattern && !new RegExp(`^(?:${schema.pattern})$`).test(value))
			out.push({ property: path, message: 'is not in the expected form', name: 'pattern' });
		if (schema.format === 'date' && !/^\d{4}-\d{2}-\d{2}$/.test(value))
			out.push({ property: path, message: 'must be a date', name: 'format' });
	} else if (t === 'number' || t === 'integer') {
		if (typeof value !== 'number' || (t === 'integer' && !Number.isInteger(value)))
			return void out.push({
				property: path,
				message: t === 'integer' ? 'must be a whole number' : 'must be a number',
				name: 'type',
			});
		if (schema.minimum !== undefined && value < schema.minimum)
			out.push({
				property: path,
				message: `must be at least ${schema.minimum}`,
				name: 'minimum',
			});
		if (schema.maximum !== undefined && value > schema.maximum)
			out.push({
				property: path,
				message: `must be at most ${schema.maximum}`,
				name: 'maximum',
			});
	} else if (t === 'boolean') {
		if (typeof value !== 'boolean')
			out.push({ property: path, message: 'must be yes or no', name: 'type' });
	} else if (t === 'array') {
		if (!Array.isArray(value))
			return void out.push({ property: path, message: 'must be a list', name: 'type' });
		if (schema.minItems !== undefined && value.length < schema.minItems)
			out.push({
				property: path,
				message: `needs at least ${schema.minItems} entries`,
				name: 'minItems',
			});
		value.forEach((x, i) =>
			check(
				(schema.items ?? { type: 'string' }) as RJSFSchema,
				x,
				`${path}.${i}`,
				`${label} ${i + 1}`,
				out,
			),
		);
	}
	if (schema.enum && !schema.enum.includes(value as never))
		out.push({ property: path, message: 'must be one of the choices', name: 'enum' });
}

function errorSchemaOf(problems: Problem[]): ErrorSchema {
	const root: Record<string, unknown> = {};
	for (const p of problems) {
		const parts = p.property.split('.').filter(Boolean);
		let node = root;
		for (const part of parts) node = (node[part] ??= {}) as Record<string, unknown>;
		((node.__errors ??= []) as string[]).push(p.message);
	}
	return root as ErrorSchema;
}

export const subsetValidator: ValidatorType = {
	validateFormData(formData, schema): ValidationData<unknown> {
		const problems: Problem[] = [];
		check(schema, formData ?? {}, '', '', problems);
		const errors: RJSFValidationError[] = problems.map((p) => ({
			property: p.property,
			message: p.message,
			name: p.name,
			stack: `${p.property} ${p.message}`,
		}));
		return { errors, errorSchema: errorSchemaOf(problems) };
	},
	toErrorList(errorSchema, fieldPath) {
		return toErrorList(errorSchema, fieldPath);
	},
	isValid(schema, formData) {
		const problems: Problem[] = [];
		check(schema, formData, '', '', problems);
		return problems.length === 0;
	},
	rawValidation(schema, formData) {
		const problems: Problem[] = [];
		check(schema as RJSFSchema, formData, '', '', problems);
		return { errors: problems as never[] };
	},
};
