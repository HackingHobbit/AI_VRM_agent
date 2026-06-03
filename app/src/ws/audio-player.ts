// Audio playback for TTS sentences. Each `tts.sentence` event carries a
// base64-encoded PCM16 mono buffer plus a list of viseme frames. We queue
// playback so consecutive sentences chain seamlessly, and schedule the
// viseme frames against the AudioContext clock so the Stage gets the right
// mouth-shape at the right moment.

export interface VisemeFrame {
  viseme: string;
  time_ms: number;
}

export type VisemeHandler = (viseme: string) => void;

export class AudioPlayer {
  private ctx: AudioContext | null = null;
  private nextStartTime = 0;
  private onViseme: VisemeHandler | null = null;
  private timers: ReturnType<typeof setTimeout>[] = [];

  setOnViseme(handler: VisemeHandler) {
    this.onViseme = handler;
  }

  /** Lazily build the AudioContext + resume it. Browsers (and WKWebView)
   *  start contexts in `suspended` state until a user gesture; calling this
   *  from a click handler unblocks playback for the lifetime of the page. */
  ensureCtx(): AudioContext {
    if (!this.ctx) this.ctx = new AudioContext();
    if (this.ctx.state === "suspended") void this.ctx.resume();
    return this.ctx;
  }

  enqueue(b64Pcm16: string, sampleRate: number, visemes: VisemeFrame[]): void {
    const ctx = this.ensureCtx();
    let startAt = Math.max(ctx.currentTime, this.nextStartTime);

    if (b64Pcm16) {
      const f32 = pcm16Base64ToFloat32(b64Pcm16);
      if (f32.length > 0) {
        const buf = ctx.createBuffer(1, f32.length, sampleRate);
        // The TS lib expects `Float32Array<ArrayBuffer>`; our helper returns
        // the generic `Float32Array<ArrayBufferLike>` since the input bytes
        // came out of a `Uint8Array`'s buffer. The data is fine — cast.
        buf.copyToChannel(f32 as unknown as Float32Array<ArrayBuffer>, 0);
        const src = ctx.createBufferSource();
        src.buffer = buf;
        src.connect(ctx.destination);
        src.start(startAt);
        this.nextStartTime = startAt + buf.duration;
      }
    }

    // Schedule viseme updates relative to the audio start. Use setTimeout
    // since the gap between "now" and `startAt` is typically tiny.
    const startInMs = Math.max(0, (startAt - ctx.currentTime) * 1000);
    for (const v of visemes) {
      const t = setTimeout(() => this.onViseme?.(v.viseme), startInMs + v.time_ms);
      this.timers.push(t);
    }
  }

  /** Stop pending playback / viseme updates. Active audio buffers keep going
   *  (we don't track them individually) but no new ones will be scheduled. */
  cancel(): void {
    for (const t of this.timers) clearTimeout(t);
    this.timers = [];
    if (this.ctx) this.nextStartTime = this.ctx.currentTime;
    this.onViseme?.("rest");
  }
}

function pcm16Base64ToFloat32(b64: string): Float32Array {
  const bin = atob(b64);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  // PCM16 little-endian — `Int16Array` over the same buffer matches.
  const i16 = new Int16Array(bytes.buffer);
  const f32 = new Float32Array(i16.length);
  for (let i = 0; i < i16.length; i++) f32[i] = i16[i] / 32768;
  return f32;
}
