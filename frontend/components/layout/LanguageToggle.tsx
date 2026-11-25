'use client';

import { usePreferences } from '@core/store';

/** EN | عربي: switches the whole app between English and Arabic (right to left). */
export const LanguageToggle = ({ current }: { current: 'en' | 'ar' }) => {
	const set = usePreferences((s) => s.setLanguage);
	return (
		<div className="ff-lang" role="group" aria-label="Language" data-no-translate>
			<button
				type="button"
				aria-pressed={current === 'en'}
				className={current === 'en' ? 'on' : ''}
				onClick={() => set('en')}
			>
				EN
			</button>
			<button
				type="button"
				aria-pressed={current === 'ar'}
				className={current === 'ar' ? 'on' : ''}
				onClick={() => set('ar')}
				lang="ar"
			>
				عربي
			</button>
		</div>
	);
};
