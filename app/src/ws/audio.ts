// Mic capture: getUserMedia → AudioWorklet → PCM16 base64 chunks.
//
// We *request* a 16 kHz AudioContext (matches Silero VAD + Whisper input).
// On macOS/Safari that request isn't always honored, so we forward the
// AudioContext's actual sample rate with each chunk; the sidecar resamples
// if needed.

const PREFERRED_SAMPLE_RATE = 16000;

export type AudioChunkHandler = (b64: string, sampleRate: number) => void;

export class MicCapture {
  private ctx: AudioContext | null = null;
  private stream: MediaStream | null = null;
  private node: AudioWorkletNode | null = null;
  private source: MediaStreamAudioSourceNode | null = null;
  private active = false;

  isActive(): boolean {
    return this.active;
  }

  async start(onChunk: AudioChunkHandler): Promise<void> {
    if (this.active) return;

    this.stream = await navigator.mediaDevices.getUserMedia({
      audio: {
        channelCount: 1,
        sampleRate: PREFERRED_SAMPLE_RATE,
        echoCancellation: true,
        noiseSuppression: true,
        autoGainControl: true,
      },
    });

    this.ctx = new AudioContext({ sampleRate: PREFERRED_SAMPLE_RATE });
    await this.ctx.audioWorklet.addModule("/pcm-worklet.js");
    this.node = new AudioWorkletNode(this.ctx, "pcm-worklet");
    this.source = this.ctx.createMediaStreamSource(this.stream);
    this.source.connect(this.node);

    const sampleRate = this.ctx.sampleRate;
    this.node.port.onmessage = (e: MessageEvent<Float32Array>) => {
      const pcm16 = float32ToPcm16(e.data);
      onChunk(bytesToBase64(new Uint8Array(pcm16.buffer)), sampleRate);
    };

    this.active = true;
  }

  stop(): void {
    if (!this.active) return;
    this.active = false;
    try {
      this.node?.port.close();
    } catch {
      /* noop */
    }
    this.node?.disconnect();
    this.source?.disconnect();
    this.node = null;
    this.source = null;
    this.stream?.getTracks().forEach((t) => t.stop());
    this.stream = null;
    // close() returns a promise but we don't need to wait.
    this.ctx?.close();
    this.ctx = null;
  }
}

function float32ToPcm16(f32: Float32Array): Int16Array {
  const i16 = new Int16Array(f32.length);
  for (let i = 0; i < f32.length; i++) {
    const s = Math.max(-1, Math.min(1, f32[i]));
    i16[i] = s < 0 ? s * 0x8000 : s * 0x7fff;
  }
  return i16;
}

function bytesToBase64(bytes: Uint8Array): string {
  // Direct String.fromCharCode loop is fastest for sub-MB chunks and avoids
  // a TextDecoder round-trip; large-buffer pathological cases don't apply
  // here (we push every ~10 ms of audio).
  let bin = "";
  const CHUNK = 0x8000;
  for (let i = 0; i < bytes.length; i += CHUNK) {
    bin += String.fromCharCode(...bytes.subarray(i, i + CHUNK));
  }
  return btoa(bin);
}
