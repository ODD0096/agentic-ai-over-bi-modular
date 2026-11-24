// The realtime voice contract the React components see (Realtime Voice Engine spec §8, slice RV-01). The speech
// server's own events (session.update, audio.*) stay inside the transport and the normalizer; WebSocket and, later,
// WebRTC feed the same domain events.

export type VoiceState =
	| 'idle'
	| 'connecting'
	| 'listening'
	| 'user_speaking'
	| 'thinking'
	| 'speaking'
	| 'muted'
	| 'paused'
	| 'reconnecting'
	| 'error'
	| 'closed';

export type VoiceEvent =
	| { type: 'session.state'; state: VoiceState }
	| { type: 'user.transcript.partial'; itemId: string; text: string; replace: boolean }
	| { type: 'user.transcript.final'; itemId: string; text: string; messageId?: string }
	| { type: 'assistant.transcript.delta'; responseId: string; text: string }
	| { type: 'assistant.transcript.final'; responseId: string; text: string; interrupted: boolean }
	| { type: 'assistant.audio.viseme'; responseId: string; viseme: string; audioTimeMs: number }
	| { type: 'agent.step'; runId: string; step: string; status: string }
	| { type: 'error'; code: string; recoverable: boolean };

export interface VoiceSessionController {
	/** `evidence`: what the page showed when the call started (Call Notch), as untrusted context for the answer */
	connect(
		conversationId?: string,
		opts?: { evidence?: string; agentName?: string },
	): Promise<void>;
	/** the microphone's level (0–1) from the session's own track: a waveform reads it, never a second capture */
	level(): number;
	/** how many words of this answer have been heard so far: captions appear as the agent says them */
	spokenWords(responseId: string): number;
	/** the loudness of the agent's voice now (0–1), for the figure's mouth */
	outputLevel(): number;
	mute(muted: boolean): void;
	pause(paused: boolean): void;
	interrupt(): void;
	selectOutputDevice?(deviceId: string): Promise<void>;
	close(): Promise<void>;
	onEvent(handler: (e: VoiceEvent) => void): () => void;
}

/** GET /api/voice/config: the caller's effective settings (platform defaults until RV-04). */
export type EffectiveVoiceConfig = {
	enabled: boolean;
	engine: string;
	engine_status: 'ready' | 'busy' | 'unavailable' | 'disabled';
	transport: 'websocket' | 'webrtc';
	input_language: string;
	output_language: string;
	voice_id: string;
	voice_gender: string;
	captions_visible: boolean;
	barge_in: boolean;
	transcript_display: 'live' | 'final_only' | 'hidden';
	transcript_persistence: string;
	available_voices: string[];
	max_session_seconds: number;
};

/** POST /api/voice/session: the one-use connect grant and where the gateway listens. */
export type VoiceSessionGrant = {
	session_id: string;
	grant: string;
	ws_url: string;
	expires_in: number;
	max_session_seconds: number;
	conversation_id: string | null;
	/** the effective settings the session runs with (voice_id picks the greeting's recording) */
	config?: { voice_id?: string };
};

/** One message of the speech server's Realtime protocol (only the fields the normalizer reads). */
export type EngineEvent = {
	type: string;
	item_id?: string;
	response_id?: string;
	delta?: string;
	transcript?: string;
	text?: string;
	response?: { id?: string; status?: string };
	error?: { type?: string; message?: string };
	[k: string]: unknown;
};
