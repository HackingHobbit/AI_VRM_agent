// AudioWorkletProcessor: streams raw mono PCM (Float32) back to the main
// thread as fast as the audio graph delivers it. The main thread converts to
// PCM16 + base64 and ships over the WS.

class PcmWorklet extends AudioWorkletProcessor {
  process(inputs) {
    const input = inputs[0];
    if (input && input[0]) {
      // Copy the frame — the buffer is reused by the audio thread.
      this.port.postMessage(new Float32Array(input[0]));
    }
    return true;
  }
}

registerProcessor("pcm-worklet", PcmWorklet);
