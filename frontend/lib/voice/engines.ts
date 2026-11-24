/* Speech engines for voice mode. The UI talks only to these two interfaces, so a realtime engine can
   replace the browser engines later without touching VoiceMode, AgentStage or ReadAloud.

   Today (browser engines, no server, no packages):
   - BrowserSpeechInput: the Web Speech API's SpeechRecognition with interim results. Chrome and Edge
     send the audio to their own speech service; Safari 17+ recognises on the device. Some embedded
     browsers (Electron-based panes) have the API but no service: start() then reports 'unavailable'.
   - BrowserSpeechOutput: speechSynthesis with the system voices. Word timings come from the
     utterance's boundary events (or, for voices without them, from an estimated timeline); visemes
     are timed per word from the text (lib/voice/visemes.ts).

   Later (realtime speech): one class implementing both SpeechInput and SpeechOutput —
   - audio in: getUserMedia → WebRTC (or a WebSocket) to the realtime model, through our server, which
     holds the provider key and the conversation;
   - server events: the user's transcript deltas → onPartial / onFinal; the agent's text deltas → onWord
     (the reveal of the spoken text); its audio → an <audio> element (speaker) and an audio-worklet
     viseme detector (e.g. HeadAudio, MIT) → onViseme. Barge-in = cancel().
   Register it in createVoiceEngines(); nothing else changes. */

import { OPENNESS, wordMs, wordVisemes, type Viseme } from './visemes';
import { sentences } from './speakable';

export type VoiceLang = 'en' | 'ar';
export type VoiceErrorCode = 'unsupported' | 'unavailable' | 'denied' | 'no-speech' | 'audio' | 'other';
export type VoiceError = { code: VoiceErrorCode; message: string };

export type InputEvents = {
	/** the agent's dialect locale (ar-AE, ar-EG …) */
	locale?: string;
	onPartial?: (text: string) => void;
	onFinal?: (text: string) => void;
	onListening?: (on: boolean) => void;
	onLevel?: (level: number) => void;
	onError?: (e: VoiceError) => void;
};
export interface SpeechInput {
	readonly kind: string;
	readonly supported: boolean;
	/** Listen for one utterance; onFinal fires when the person stops talking. */
	/** `locale` refines the language (ar-AE, ar-EG …: the agent's dialect) */
	start(lang: VoiceLang, ev: InputEvents, locale?: string): void;
	stop(): void;
}

export type SpeakEvents = {
	/** the agent's dialect locale and voice gender */
	voice?: VoicePref;
	onStart?: () => void;
	/** index into the words of the text (split on spaces), as it is spoken */
	onWord?: (index: number) => void;
	onViseme?: (v: Viseme, openness: number) => void;
	onEnd?: () => void;
	onError?: (e: VoiceError) => void;
};
export type VoicePref = { locale?: string; gender?: 'male' | 'female' };

export interface SpeechOutput {
	readonly kind: string;
	readonly supported: boolean;
	readonly speaking: boolean;
	/** `voice` prefers a locale (the agent's dialect) and a male or female voice */
	speak(text: string, lang: VoiceLang, ev: SpeakEvents, voice?: VoicePref): void;
	cancel(): void;
}

// ---------------------------------------------------------------- input

type Rec = {
	lang: string;
	continuous: boolean;
	interimResults: boolean;
	maxAlternatives: number;
	start(): void;
	stop(): void;
	abort(): void;
	onresult: ((e: { resultIndex: number; results: ArrayLike<{ isFinal: boolean; 0: { transcript: string } }> }) => void) | null;
	onerror: ((e: { error: string }) => void) | null;
	onend: (() => void) | null;
	onstart: (() => void) | null;
};
type RecCtor = new () => Rec;
const recCtor = (): RecCtor | null =>
	typeof window === 'undefined' ? null : ((window as unknown as { SpeechRecognition?: RecCtor; webkitSpeechRecognition?: RecCtor }).SpeechRecognition ??
		(window as unknown as { webkitSpeechRecognition?: RecCtor }).webkitSpeechRecognition ?? null);

const MESSAGES: Record<VoiceErrorCode, string> = {
	unsupported: 'Speech recognition is not available in this browser. Type instead — your agent still speaks. (Chrome, Edge and Safari support it.)',
	unavailable: 'This browser has no speech service. Type instead — your agent still speaks, or open the app in Chrome, Edge or Safari.',
	denied: 'The microphone is blocked. Allow it in the browser’s site settings, or type instead.',
	'no-speech': 'I did not hear anything. Speak again, or type.',
	audio: 'No microphone was found.',
	other: 'Speech recognition stopped unexpectedly. Try again, or type.',
};
export const voiceError = (code: VoiceErrorCode): VoiceError => ({ code, message: MESSAGES[code] });

export class BrowserSpeechInput implements SpeechInput {
	readonly kind = 'browser';
	private rec: Rec | null = null;
	private meter: { stream: MediaStream; ctx: AudioContext; raf: number } | null = null;
	get supported() {
		return !!recCtor();
	}
	start(lang: VoiceLang, ev: InputEvents, locale?: string) {
		const Ctor = recCtor();
		if (!Ctor) return ev.onError?.(voiceError('unsupported'));
		this.stop();
		const rec = new Ctor();
		this.rec = rec;
		const loc = locale ?? ev.locale;
		rec.lang = lang === 'ar' ? (loc?.startsWith('ar') ? loc : 'ar-SA') : 'en-US';
		rec.continuous = false; // one utterance: it ends when the person stops talking
		rec.interimResults = true;
		rec.maxAlternatives = 1;
		let finalText = '';
		let heard = false;
		rec.onstart = () => {
			ev.onListening?.(true);
			void this.startMeter(ev);
		};
		rec.onresult = (e) => {
			heard = true;
			let interim = '';
			for (let i = e.resultIndex; i < e.results.length; i++) {
				const r = e.results[i];
				if (r.isFinal) finalText += r[0].transcript;
				else interim += r[0].transcript;
			}
			ev.onPartial?.((finalText + ' ' + interim).replace(/\s+/g, ' ').trim());
		};
		rec.onerror = (e) => {
			const code: VoiceErrorCode =
				e.error === 'not-allowed' || e.error === 'service-not-allowed' ? 'denied'
				: e.error === 'network' ? 'unavailable'
				: e.error === 'no-speech' ? 'no-speech'
				: e.error === 'audio-capture' ? 'audio'
				: e.error === 'aborted' ? 'other' : 'other';
			if (e.error !== 'aborted') ev.onError?.(voiceError(code));
		};
		rec.onend = () => {
			this.stopMeter();
			ev.onListening?.(false);
			if (this.rec !== rec) return;
			this.rec = null;
			const t = finalText.trim();
			if (t) ev.onFinal?.(t);
			else if (!heard) ev.onFinal?.('');
		};
		try {
			rec.start();
		} catch {
			ev.onError?.(voiceError('other'));
		}
	}
	stop() {
		const r = this.rec;
		this.rec = null;
		this.stopMeter();
		try {
			r?.abort();
		} catch {
			/* already stopped */
		}
	}
	/** The microphone level while listening, for the figure to react to (best effort). */
	private async startMeter(ev: InputEvents) {
		if (!ev.onLevel || !navigator.mediaDevices?.getUserMedia) return;
		try {
			const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
			const ctx = new AudioContext();
			const an = ctx.createAnalyser();
			an.fftSize = 512;
			ctx.createMediaStreamSource(stream).connect(an);
			const buf = new Uint8Array(an.fftSize);
			const tick = () => {
				an.getByteTimeDomainData(buf);
				let sum = 0;
				for (const b of buf) sum += (b - 128) * (b - 128);
				ev.onLevel?.(Math.min(1, Math.sqrt(sum / buf.length) / 40));
				if (this.meter) this.meter.raf = requestAnimationFrame(tick);
			};
			this.meter = { stream, ctx, raf: requestAnimationFrame(tick) };
		} catch {
			/* no level meter; recognition still works */
		}
	}
	private stopMeter() {
		if (!this.meter) return;
		cancelAnimationFrame(this.meter.raf);
		this.meter.stream.getTracks().forEach((t) => t.stop());
		void this.meter.ctx.close().catch(() => undefined);
		this.meter = null;
	}
}

// ---------------------------------------------------------------- recorded speech, read by Whisper on the host

/** Speech level (0–1) that counts as talking. */
const VOICE_LEVEL = 0.1;

async function transcribe(blob: Blob, lang: VoiceLang): Promise<string> {
	const buf = new Uint8Array(await blob.arrayBuffer());
	let bin = '';
	for (let i = 0; i < buf.length; i += 0x8000) bin += String.fromCharCode(...buf.subarray(i, i + 0x8000));
	const res = await fetch('/api/ecl-dashboard/transcribe', {
		method: 'POST',
		headers: { 'Content-Type': 'application/json' },
		body: JSON.stringify({ audio: btoa(bin), lang }),
	});
	if (!res.ok) throw new Error(`transcribe ${res.status}`);
	return String(((await res.json()) as { text?: string }).text ?? '').trim();
}

type Capture = { stream: MediaStream; ctx: AudioContext; rec: MediaRecorder; chunks: Blob[]; raf: number; peak: number };

async function capture(onLevel?: (l: number) => void, onTick?: (level: number) => void): Promise<Capture> {
	const stream = await navigator.mediaDevices.getUserMedia({ audio: { echoCancellation: true, noiseSuppression: true } });
	const ctx = new AudioContext();
	const an = ctx.createAnalyser();
	an.fftSize = 512;
	ctx.createMediaStreamSource(stream).connect(an);
	const rec = new MediaRecorder(stream);
	const c: Capture = { stream, ctx, rec, chunks: [], raf: 0, peak: 0 };
	rec.ondataavailable = (e) => e.data.size && c.chunks.push(e.data);
	rec.start(250);
	const buf = new Uint8Array(an.fftSize);
	const tick = () => {
		an.getByteTimeDomainData(buf);
		let sum = 0;
		for (const b of buf) sum += (b - 128) * (b - 128);
		const level = Math.min(1, Math.sqrt(sum / buf.length) / 40);
		c.peak = Math.max(c.peak, level);
		onLevel?.(level);
		onTick?.(level);
		c.raf = requestAnimationFrame(tick);
	};
	c.raf = requestAnimationFrame(tick);
	return c;
}

function finish(c: Capture): Promise<Blob> {
	cancelAnimationFrame(c.raf);
	return new Promise((resolve) => {
		const done = () => {
			c.stream.getTracks().forEach((t) => t.stop());
			void c.ctx.close().catch(() => undefined);
			resolve(new Blob(c.chunks, { type: c.rec.mimeType || 'audio/webm' }));
		};
		if (c.rec.state === 'inactive') return done();
		c.rec.onstop = done;
		c.rec.stop();
	});
}

/** Records one utterance (it ends after a pause) and has Whisper on the host read it. */
export class RecorderSpeechInput implements SpeechInput {
	readonly kind = 'recorder';
	private c: Capture | null = null;
	private token = 0;
	get supported() {
		return typeof window !== 'undefined' && typeof MediaRecorder !== 'undefined' && !!navigator.mediaDevices?.getUserMedia;
	}
	start(lang: VoiceLang, ev: InputEvents) {
		this.stop();
		const token = ++this.token;
		const began = Date.now();
		let spoke = 0;
		let last = 0;
		let ending = false;
		const end = async () => {
			if (ending || !this.c || token !== this.token) return;
			ending = true;
			const c = this.c;
			this.c = null;
			ev.onListening?.(false);
			const blob = await finish(c);
			if (!spoke) return ev.onFinal?.('');
			ev.onPartial?.('…');
			try {
				const text = await transcribe(blob, lang);
				if (token === this.token) ev.onFinal?.(text);
			} catch {
				if (token === this.token) ev.onError?.(voiceError('unavailable'));
			}
		};
		capture(ev.onLevel, (level) => {
			const now = Date.now();
			if (level > VOICE_LEVEL) {
				spoke ||= now;
				last = now;
			}
			// a pause after speech, nothing said for 9 s, or 30 s in all
			if ((spoke && now - last > 1100) || (!spoke && now - began > 9000) || now - began > 30000) void end();
		})
			.then((c) => {
				if (token !== this.token) return void finish(c);
				this.c = c;
				ev.onListening?.(true);
			})
			.catch(() => ev.onError?.(voiceError('denied')));
	}
	stop() {
		this.token++;
		const c = this.c;
		this.c = null;
		if (c) void finish(c);
	}
}

/** The browser's own recognition first (it shows the words as you speak); when it hears nothing while the microphone
    clearly picked up speech, or its service fails, the same utterance is read by Whisper on the host from a recording
    made alongside, and Whisper is used from then on in this visit. */
let browserWorks: boolean | null = null;

export class HybridSpeechInput implements SpeechInput {
	readonly kind = 'hybrid';
	private browser = new BrowserSpeechInput();
	private recorder = new RecorderSpeechInput();
	private side: Promise<Capture | null> | null = null;
	get supported() {
		return this.browser.supported || this.recorder.supported;
	}
	start(lang: VoiceLang, ev: InputEvents, locale?: string) {
		this.stop();
		if (browserWorks === false || !this.browser.supported) return this.recorder.start(lang, ev);
		let decided = false;
		let words = false;
		// a watchdog on the recording made alongside: speech, then a pause, and not one word from the browser means its
		// recognition hangs (some browsers neither answer nor fail): stop it and read the recording instead
		let spoke = 0;
		let last = 0;
		const side = (this.side = this.recorder.supported
			? capture(undefined, (level) => {
					const now = Date.now();
					if (level > VOICE_LEVEL) {
						spoke ||= now;
						last = now;
					}
					if (!decided && !words && spoke && now - last > 1500) {
						this.browser.stop();
						void fallback(true);
					}
				}).catch(() => null)
			: Promise.resolve(null));
		const fallback = async (silent: boolean, err?: VoiceError) => {
			if (decided) return;
			decided = true;
			const c = await side;
			if (this.side !== side) return;
			this.side = null;
			const blob = c ? await finish(c) : null;
			if (c && blob && c.peak > VOICE_LEVEL * 1.5) {
				browserWorks = false; // speech was there, the browser gave nothing: Whisper from now on
				ev.onPartial?.('…');
				try {
					return ev.onFinal?.(await transcribe(blob, lang));
				} catch {
					return ev.onError?.(voiceError('unavailable'));
				}
			}
			if (err && (err.code === 'unavailable' || err.code === 'other' || err.code === 'audio')) {
				browserWorks = false;
				return this.recorder.start(lang, ev);
			}
			if (err) return ev.onError?.(err);
			if (silent) ev.onFinal?.('');
		};
		this.browser.start(
			lang,
			{
				...ev,
				onPartial: (t) => {
					if (t) words = true;
					ev.onPartial?.(t);
				},
				onFinal: (t) => {
					if (decided) return;
					if (t) {
						decided = true;
						browserWorks = true;
						const s = this.side;
						this.side = null;
						void s?.then((c) => c && finish(c));
						return ev.onFinal?.(t);
					}
					void fallback(true);
				},
				onError: (e) => {
					if (!decided) void fallback(false, e);
				},
			},
			locale,
		);
	}
	stop() {
		this.browser.stop();
		this.recorder.stop();
		const s = this.side;
		this.side = null;
		void s?.then((c) => c && finish(c));
	}
}

// ---------------------------------------------------------------- output

// voice names that tell a voice's gender (system voices carry no gender field)
const FEMALE = /\b(laila|layla|mariam|maryam|salma|hoda|huda|zariyah|amina|fatima|noura|reem|sara|lana|mouna|amal|rana|dalia|zeina|samantha|karen|moira|tessa|serena|victoria|allison|ava|susan|zira|aria|jenny|libby|sonia|female|woman)\b/i;
const MALE = /\b(majed|maged|tarik|tariq|hamed|naayf|shakir|fahed|omar|hamdan|jamal|bassel|moaz|taim|daniel|alex|fred|tom|aaron|arthur|oliver|guy|ryan|david|mark|male|man)\b/i;
export const voiceGender = (v: SpeechSynthesisVoice): 'male' | 'female' | null => (FEMALE.test(v.name) ? 'female' : MALE.test(v.name) ? 'male' : null);

/** The best system voice: the agent's locale (dialect) and gender first, then natural/enhanced voices. */
export function pickVoice(lang: VoiceLang, pref?: VoicePref): SpeechSynthesisVoice | null {
	if (typeof speechSynthesis === 'undefined') return null;
	const voices = speechSynthesis.getVoices();
	const prefix = lang === 'ar' ? 'ar' : 'en';
	const want = lang === 'ar' ? (pref?.locale ?? 'ar-SA') : 'en-US';
	const mine = voices.filter((v) => v.lang.toLowerCase().startsWith(prefix));
	const score = (v: SpeechSynthesisVoice) =>
		(v.lang.toLowerCase() === want.toLowerCase() ? 6 : 0) +
		(pref?.gender && voiceGender(v) === pref.gender ? 5 : pref?.gender && voiceGender(v) ? -3 : 0) +
		(/natural|neural|premium|enhanced|siri/i.test(v.name) ? 4 : 0) +
		(/google|microsoft/i.test(v.name) ? 2 : 0) +
		(v.localService ? 1 : 0);
	return mine.sort((a, b) => score(b) - score(a))[0] ?? null;
}

export class BrowserSpeechOutput implements SpeechOutput {
	readonly kind = 'browser';
	private timers: ReturnType<typeof setTimeout>[] = [];
	private token = 0;
	private _speaking = false;
	rate = 1.02;
	get supported() {
		return typeof window !== 'undefined' && 'speechSynthesis' in window;
	}
	get speaking() {
		return this._speaking;
	}
	speak(text: string, lang: VoiceLang, ev: SpeakEvents, pref?: VoicePref) {
		if (!this.supported) return ev.onError?.({ code: 'unsupported', message: 'This browser cannot speak.' });
		this.cancel();
		const token = ++this.token;
		const words = text.split(/\s+/).filter(Boolean);
		const chunks = sentences(words.join(' '));
		// word offset of each chunk inside `words`
		const offsets: number[] = [];
		let n = 0;
		for (const c of chunks) {
			offsets.push(n);
			n += c.split(/\s+/).filter(Boolean).length;
		}
		this._speaking = true;
		ev.onStart?.();
		pref = pref ?? ev.voice;
		const voice = pickVoice(lang, pref);
		// no voice of the wanted gender on this system: shift the pitch a little rather than sound wrong
		const pitch = pref?.gender && voice && voiceGender(voice) && voiceGender(voice) !== pref.gender ? (pref.gender === 'female' ? 1.25 : 0.8) : 1;
		const say = (k: number) => {
			if (token !== this.token) return;
			if (k >= chunks.length) return this.finish(ev);
			const chunk = chunks[k];
			const cw = chunk.split(/\s+/).filter(Boolean);
			const starts: number[] = [];
			let pos = 0;
			for (const w of cw) {
				const i = chunk.indexOf(w, pos);
				starts.push(i);
				pos = i + w.length;
			}
			const u = new SpeechSynthesisUtterance(chunk);
			u.lang = voice?.lang ?? (lang === 'ar' ? (pref?.locale ?? 'ar-SA') : 'en-US');
			u.pitch = pitch;
			if (voice) u.voice = voice;
			u.rate = this.rate;
			let gotBoundary = false;
			let fallback: ReturnType<typeof setTimeout> | null = null;
			const wordAt = (wi: number) => {
				if (token !== this.token || wi >= cw.length) return;
				ev.onWord?.(offsets[k] + wi);
				this.playWord(cw[wi], ev);
			};
			u.onstart = () => {
				wordAt(0);
				// voices without boundary events: walk the words on an estimated timeline
				fallback = setTimeout(() => {
					if (gotBoundary) return;
					let t = 0;
					for (let wi = 1; wi < cw.length; wi++) {
						t += wordMs(cw[wi - 1], this.rate) + 40;
						this.timers.push(setTimeout(() => wordAt(wi), t - 350));
					}
				}, 350);
				this.timers.push(fallback);
			};
			u.onboundary = (e) => {
				if (e.name && e.name !== 'word') return;
				gotBoundary = true;
				const wi = starts.findIndex((s, i) => e.charIndex >= s && (i === starts.length - 1 || e.charIndex < starts[i + 1]));
				if (wi > 0) wordAt(wi);
			};
			let ended = false;
			u.onend = () => {
				// some browsers end an utterance twice; go on to the next sentence only once
				if (ended) return;
				ended = true;
				if (fallback) clearTimeout(fallback);
				ev.onViseme?.('rest', 0);
				say(k + 1);
			};
			u.onerror = (e) => {
				if (token !== this.token) return;
				if ((e as SpeechSynthesisErrorEvent).error === 'interrupted' || (e as SpeechSynthesisErrorEvent).error === 'canceled') return;
				ev.onError?.({ code: 'other', message: 'The voice stopped unexpectedly.' });
				this.finish(ev);
			};
			speechSynthesis.speak(u);
		};
		// voices load asynchronously the first time
		// (start once: the event and the fallback timer used to both start it, so the answer was said twice)
		if (!speechSynthesis.getVoices().length) {
			let started = false;
			const go = () => {
				if (started) return;
				started = true;
				speechSynthesis.removeEventListener('voiceschanged', go);
				say(0);
			};
			speechSynthesis.addEventListener('voiceschanged', go, { once: true });
			this.timers.push(setTimeout(go, 600));
		} else say(0);
	}
	/** One word's mouth shapes over its estimated duration. */
	private playWord(word: string, ev: SpeakEvents) {
		const vs = wordVisemes(word);
		const step = wordMs(word, this.rate) / (vs.length + 0.5);
		vs.forEach((v, i) => this.timers.push(setTimeout(() => ev.onViseme?.(v, OPENNESS[v]), i * step)));
		this.timers.push(setTimeout(() => ev.onViseme?.('M', OPENNESS.M), vs.length * step));
	}
	private finish(ev: SpeakEvents) {
		this._speaking = false;
		this.clear();
		ev.onViseme?.('rest', 0);
		ev.onEnd?.();
	}
	private clear() {
		this.timers.forEach(clearTimeout);
		this.timers = [];
	}
	cancel() {
		this.token++;
		this.clear();
		this._speaking = false;
		if (this.supported) speechSynthesis.cancel();
	}
}

// ---------------------------------------------------------------- the engines in use

let sharedOutput: SpeechOutput | null = null;

/** Today: the browser engines. A realtime engine is registered here when it exists. */
export function createVoiceEngines(): { input: SpeechInput; output: SpeechOutput } {
	return { input: new HybridSpeechInput(), output: speechOutput() };
}

/** One voice for the whole page: a new "Read aloud" stops the one before it. */
export function speechOutput(): SpeechOutput {
	sharedOutput ??= new BrowserSpeechOutput();
	return sharedOutput;
}
