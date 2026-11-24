/** The interface language the page was rendered in (set by the language toggle's cookie). */
export const uiLang = (): 'en' | 'ar' =>
	typeof document !== 'undefined' && document.documentElement.lang === 'ar' ? 'ar' : 'en';

export const hasArabic = (s: string) => /[؀-ۿ]/.test(s);
