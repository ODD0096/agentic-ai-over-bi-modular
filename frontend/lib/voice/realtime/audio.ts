// Microphone in, speech out, for the realtime session (Realtime Voice Engine spec §9, RV-01).
// - One microphone track per session: the capture also reports its level, so a waveform (Call Notch's MicWave)
//   reads it here instead of opening a second getUserMedia (the double capture the spec forbids).
// - The worklet turns the device rate into 16 kHz mono PCM16 in 20 ms frames, the speech server's native rate.
// - Playback queues the engine's PCM16 chunks gaplessly; flush() stops what is playing at once (barge-in, Stop).
// - stop()/close() release the track, the worklet, the audio context: no listening after the session.

const RATE = 16000;

const WORKLET = `
class Pcm16 extends AudioWorkletProcessor {
  constructor(o) { super(); this.ratio = sampleRate / ${RATE}; this.acc = []; this.pos = 0; this.frame = ${RATE / 50}; }
  process(inputs) {
    const ch = inputs[0] && inputs[0][0];
    if (!ch) return true;
    let sum = 0;
    for (let i = 0; i < ch.length; i++) sum += ch[i] * ch[i];
    for (; this.pos < ch.length; this.pos += this.ratio) this.acc.push(ch[Math.floor(this.pos)]);
    this.pos -= ch.length;
    while (this.acc.length >= this.frame) {
      const f = this.acc.splice(0, this.frame);
      const out = new Int16Array(f.length);
      for (let i = 0; i < f.length; i++) out[i] = Math.max(-1, Math.min(1, f[i])) * 0x7fff;
      this.port.postMessage({ pcm: out.buffer, level: Math.sqrt(sum / ch.length) }, [out.buffer]);
    }
    return true;
  }
}
registerProcessor('pcm16', Pcm16);`;

export function toBase64(buf: ArrayBuffer): string {
	const bytes = new Uint8Array(buf);
	let s = '';
	for (let i = 0; i < bytes.length; i += 0x8000)
		s += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
	return btoa(s);
}

export function fromBase64(b64: string): Int16Array {
	const s = atob(b64);
	const out = new Int16Array(s.length >> 1);
	for (let i = 0; i < out.length; i++)
		out[i] = s.charCodeAt(2 * i) | (s.charCodeAt(2 * i + 1) << 8);
	return out;
}

// Chrome and Safari start an AudioContext suspended unless it is made (or resumed) during the person's click. A call
// first asks our API for a session and the browser for the microphone, which ends that moment; so the click that
// opens the call primes both contexts here, and the session uses them (the "no sound at all" of 22 Nov 2026).
const primed: { play?: AudioContext; mic?: AudioContext } = {};

/** Call synchronously in the click that starts a call (Talk, Call Notch). */
export function primeVoiceAudio(): void {
	if (typeof window === 'undefined') return;
	try {
		if (!primed.play || primed.play.state === 'closed')
			primed.play = new AudioContext({ sampleRate: RATE });
		if (!primed.mic || primed.mic.state === 'closed') primed.mic = new AudioContext();
		void primed.play.resume();
		void primed.mic.resume();
	} catch {
		/* no Web Audio: the session reports it */
	}
}

/** The primed context (shared: a session never closes it; React may mount a session twice), else a new one. */
function take(kind: 'play' | 'mic'): { ctx: AudioContext; shared: boolean } {
	const c = primed[kind];
	if (c && c.state !== 'closed') return { ctx: c, shared: true };
	return {
		ctx: kind === 'play' ? new AudioContext({ sampleRate: RATE }) : new AudioContext(),
		shared: false,
	};
}

export interface MicCapture {
	start(onFrame: (pcm16: ArrayBuffer) => void): Promise<void>;
	setMuted(muted: boolean): void;
	level(): number;
	stop(): void;
}

export interface SpeechPlayer {
	play(pcm16: Int16Array): void;
	/** a recorded clip (the greeting), queued like the engine's audio */
	playFile?(data: ArrayBuffer): Promise<void>;
	/** the player's clock (s) and when the queued audio ends: captions follow what has actually been played */
	now(): number;
	scheduledEnd(): number;
	/** the loudness of what is playing (0–1): the agent's mouth follows it */
	level(): number;
	flush(): void;
	setPaused(paused: boolean): void;
	speaking(): boolean;
	close(): void;
	selectOutputDevice?(deviceId: string): Promise<void>;
}

export function browserMic(deviceId?: string): MicCapture {
	let ctx: AudioContext | null = null;
	let stream: MediaStream | null = null;
	let node: AudioWorkletNode | null = null;
	let muted = false;
	let micShared = false;
	let lvl = 0;
	return {
		async start(onFrame) {
			stream = await navigator.mediaDevices.getUserMedia({
				audio: {
					echoCancellation: true,
					noiseSuppression: true,
					...(deviceId ? { deviceId } : {}),
				},
			});
			const t = take('mic');
			ctx = t.ctx;
			micShared = t.shared;
			await ctx.resume();
			const url = URL.createObjectURL(new Blob([WORKLET], { type: 'text/javascript' }));
			await ctx.audioWorklet.addModule(url);
			URL.revokeObjectURL(url);
			node = new AudioWorkletNode(ctx, 'pcm16');
			node.port.onmessage = (e: MessageEvent<{ pcm: ArrayBuffer; level: number }>) => {
				lvl = muted ? 0 : e.data.level;
				if (!muted) onFrame(e.data.pcm);
			};
			ctx.createMediaStreamSource(stream).connect(node);
		},
		setMuted(m) {
			muted = m;
			stream?.getAudioTracks().forEach((t) => (t.enabled = !m));
		},
		level: () => lvl,
		stop() {
			node?.port.close();
			node?.disconnect();
			stream?.getTracks().forEach((t) => t.stop());
			if (!micShared) void ctx?.close();
			ctx = stream = node = null;
		},
	};
}

export function browserPlayer(): SpeechPlayer {
	const { ctx, shared } = take('play');
	void ctx.resume();
	let at = 0;
	const live = new Set<AudioBufferSourceNode>();
	const analyser = ctx.createAnalyser();
	analyser.fftSize = 512;
	analyser.connect(ctx.destination);
	const samples = new Float32Array(analyser.fftSize);
	return {
		now: () => ctx.currentTime,
		scheduledEnd: () => Math.max(at, ctx.currentTime),
		level() {
			if (!live.size) return 0;
			analyser.getFloatTimeDomainData(samples);
			let sum = 0;
			for (let i = 0; i < samples.length; i++) sum += samples[i]! * samples[i]!;
			return Math.min(1, Math.sqrt(sum / samples.length) * 4);
		},
		async playFile(data) {
			const buf = await ctx.decodeAudioData(data);
			const src = ctx.createBufferSource();
			src.buffer = buf;
			src.connect(analyser);
			at = Math.max(at, ctx.currentTime);
			src.start(at);
			at += buf.duration;
			live.add(src);
			src.onended = () => live.delete(src);
		},
		play(pcm) {
			if (ctx.state === 'suspended') void ctx.resume();
			const buf = ctx.createBuffer(1, pcm.length, RATE);
			const ch = buf.getChannelData(0);
			for (let i = 0; i < pcm.length; i++) ch[i] = pcm[i]! / 0x8000;
			const src = ctx.createBufferSource();
			src.buffer = buf;
			src.connect(analyser);
			at = Math.max(at, ctx.currentTime);
			src.start(at);
			at += buf.duration;
			live.add(src);
			src.onended = () => live.delete(src);
		},
		flush() {
			live.forEach((s) => {
				try {
					s.stop();
				} catch {
					/* already ended */
				}
			});
			live.clear();
			at = ctx.currentTime;
		},
		setPaused(p) {
			void (p ? ctx.suspend() : ctx.resume());
		},
		speaking: () => live.size > 0,
		close() {
			this.flush();
			analyser.disconnect();
			if (!shared) void ctx.close();
		},
		async selectOutputDevice(deviceId) {
			const c = ctx as AudioContext & { setSinkId?: (id: string) => Promise<void> };
			if (c.setSinkId) await c.setSinkId(deviceId);
		},
	};
}
