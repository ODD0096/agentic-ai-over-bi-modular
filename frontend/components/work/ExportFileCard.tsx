'use client';

/* The file an export task is about (owner, 19 Nov 2026: "when I export a file, a task is made where I can find the
   PowerPoint"): its name, kind and size, with a download. The same file is listed on Spaces → Exports. */

export type ExportFileRef = {
	id: number;
	title: string;
	format: string;
	size: number;
	filename?: string;
};

const KIND: Record<string, string> = {
	pptx: 'PowerPoint',
	docx: 'Word',
	xlsx: 'Excel',
	pdf: 'PDF',
	csv: 'CSV',
};

export const fileSize = (n: number) =>
	n >= 1024 * 1024
		? `${(n / 1024 / 1024).toFixed(1)} MB`
		: `${Math.max(1, Math.round(n / 1024))} KB`;

export const isExportFileRef = (v: unknown): v is ExportFileRef =>
	!!v && typeof v === 'object' && typeof (v as ExportFileRef).id === 'number';

export const ExportFileCard = ({ file }: { file: ExportFileRef }) => (
	<div className="flex items-center gap-3 rounded-2xl border border-[var(--ff-border-subtle)] bg-[var(--ff-surface-2)] px-4 py-3 shadow-[var(--ff-shadow)]">
		<span className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[var(--ff-accent)] text-[11px] font-bold text-[var(--ff-on-accent,#1c1c1f)] uppercase">
			{file.format}
		</span>
		<span className="min-w-0 flex-1">
			<span
				className="block truncate font-semibold text-[var(--ff-title)]"
				title={file.title}
			>
				{file.filename ?? file.title}
			</span>
			<span className="block text-xs text-[var(--ff-fg-muted)]">
				{KIND[file.format] ?? file.format.toUpperCase()} · {fileSize(file.size)}
			</span>
		</span>
		<a
			href={`/api/exports/${file.id}/file`}
			download={file.filename ?? `${file.title}.${file.format}`}
			className="rounded-full bg-[var(--ff-solid,#1c1c1f)] px-4 py-2 text-sm font-semibold text-[var(--ff-on-solid,#fff)] hover:bg-[var(--ff-accent)] hover:text-[var(--ff-on-accent,#1c1c1f)]"
		>
			Download
		</a>
	</div>
);
