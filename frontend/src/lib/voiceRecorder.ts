export interface RecordedAudio {
  data: string;
  mimeType: string;
  durationMs: number;
}

export interface VoiceRecorderSession {
  stop: () => Promise<RecordedAudio>;
  cancel: () => void;
}

const TARGET_SAMPLE_RATE = 16000;

function downsampleBuffer(
  buffer: Float32Array,
  inputRate: number,
  targetRate: number,
): Float32Array {
  if (targetRate >= inputRate || inputRate <= 0) return buffer;
  const ratio = inputRate / targetRate;
  const outLength = Math.max(1, Math.round(buffer.length / ratio));
  const result = new Float32Array(outLength);
  let offsetResult = 0;
  let offsetBuffer = 0;
  while (offsetResult < result.length) {
    const nextOffsetBuffer = Math.min(buffer.length, Math.round((offsetResult + 1) * ratio));
    let accum = 0;
    let count = 0;
    for (let i = offsetBuffer; i < nextOffsetBuffer; i += 1) {
      accum += buffer[i];
      count += 1;
    }
    result[offsetResult] = count > 0 ? accum / count : 0;
    offsetResult += 1;
    offsetBuffer = nextOffsetBuffer;
  }
  return result;
}

function encodeMonoWav(samples: Float32Array, sampleRate: number): Uint8Array {
  const byteLength = 44 + samples.length * 2;
  const buffer = new ArrayBuffer(byteLength);
  const view = new DataView(buffer);

  const writeStr = (offset: number, str: string) => {
    for (let i = 0; i < str.length; i += 1) {
      view.setUint8(offset + i, str.charCodeAt(i));
    }
  };

  writeStr(0, "RIFF");
  view.setUint32(4, 36 + samples.length * 2, true);
  writeStr(8, "WAVE");
  writeStr(12, "fmt ");
  view.setUint32(16, 16, true); // PCM chunk size
  view.setUint16(20, 1, true); // PCM format
  view.setUint16(22, 1, true); // mono
  view.setUint32(24, sampleRate, true);
  view.setUint32(28, sampleRate * 2, true);
  view.setUint16(32, 2, true);
  view.setUint16(34, 16, true);
  writeStr(36, "data");
  view.setUint32(40, samples.length * 2, true);

  let offset = 44;
  for (let i = 0; i < samples.length; i += 1) {
    const s = Math.max(-1, Math.min(1, samples[i]));
    view.setInt16(offset, s < 0 ? s * 0x8000 : s * 0x7fff, true);
    offset += 2;
  }
  return new Uint8Array(buffer);
}

function bytesToBase64(bytes: Uint8Array): string {
  let binary = "";
  const chunkSize = 0x8000;
  for (let i = 0; i < bytes.length; i += chunkSize) {
    const slice = bytes.subarray(i, i + chunkSize);
    binary += String.fromCharCode(...slice);
  }
  return btoa(binary);
}

export function canUseWebVoiceRecorder(): boolean {
  return Boolean(
    typeof navigator !== "undefined" &&
      navigator.mediaDevices &&
      typeof navigator.mediaDevices.getUserMedia === "function" &&
      typeof window !== "undefined" &&
      (window.AudioContext || (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext),
  );
}

export async function startWebVoiceRecording(): Promise<VoiceRecorderSession> {
  if (!canUseWebVoiceRecorder()) {
    throw new Error("Web audio recording is unavailable in this environment.");
  }

  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
  const AudioCtx =
    window.AudioContext ||
    (window as unknown as { webkitAudioContext: typeof AudioContext }).webkitAudioContext;
  const ctx = new AudioCtx();
  const source = ctx.createMediaStreamSource(stream);
  const processor = ctx.createScriptProcessor(4096, 1, 1);
  const chunks: Float32Array[] = [];
  const startedAt = Date.now();
  let closed = false;

  processor.onaudioprocess = (event: AudioProcessingEvent) => {
    if (closed) return;
    const channelData = event.inputBuffer.getChannelData(0);
    chunks.push(new Float32Array(channelData));
  };

  source.connect(processor);
  processor.connect(ctx.destination);

  const cleanup = () => {
    if (closed) return;
    closed = true;
    try {
      processor.disconnect();
      source.disconnect();
    } catch {
      // ignore disconnect errors
    }
    for (const track of stream.getTracks()) {
      track.stop();
    }
    ctx.close().catch(() => {});
  };

  return {
    cancel: () => {
      cleanup();
    },
    stop: async () => {
      const sampleRate = ctx.sampleRate || TARGET_SAMPLE_RATE;
      const durationMs = Math.max(100, Date.now() - startedAt);
      cleanup();

      const totalLength = chunks.reduce((sum, arr) => sum + arr.length, 0);
      const merged = new Float32Array(totalLength);
      let pos = 0;
      for (const arr of chunks) {
        merged.set(arr, pos);
        pos += arr.length;
      }

      const targetRate = sampleRate > TARGET_SAMPLE_RATE ? TARGET_SAMPLE_RATE : sampleRate;
      const downsampled = downsampleBuffer(merged, sampleRate, targetRate);
      const wavBytes = encodeMonoWav(downsampled, targetRate);
      return {
        data: bytesToBase64(wavBytes),
        mimeType: "audio/wav",
        durationMs,
      };
    },
  };
}

export function formatDurationMs(ms?: number): string {
  const totalSec = Math.max(0, Math.round((ms || 0) / 1000));
  const mins = Math.floor(totalSec / 60);
  const secs = totalSec % 60;
  return `${mins}:${secs < 10 ? "0" : ""}${secs}`;
}
