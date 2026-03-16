export type AudioStreamHandler = {
  onAudioStart(meta: { format: string; mimeType: string }): void;
  onAudioChunk(chunk: ArrayBuffer): void;
  onAudioEnd(): void;
};

export class AudioPlayer implements AudioStreamHandler {
  private audioElement: HTMLAudioElement | null = null;
  private streamMimeType = "audio/ogg;codecs=opus";
  private chunkQueue: ArrayBuffer[] = [];
  private streamResolve: (() => void) | null = null;
  private streamReject: ((err: Error) => void) | null = null;
  private streamPromise: Promise<void> | null = null;

  async play(payload: ArrayBuffer, mimeType = "audio/wav"): Promise<void> {
    this.stop();
    const blob = new Blob([payload], { type: mimeType });
    const objectUrl = URL.createObjectURL(blob);
    const audio = new Audio(objectUrl);
    this.audioElement = audio;

    await audio.play();

    await new Promise<void>((resolve, reject) => {
      audio.onended = () => {
        URL.revokeObjectURL(objectUrl);
        resolve();
      };
      audio.onerror = () => {
        URL.revokeObjectURL(objectUrl);
        reject(new Error("Audio playback failed"));
      };
    });
  }

  onAudioStart(meta: { format: string; mimeType: string }): void {
    this.stopStream();
    this.streamMimeType = meta.mimeType || `audio/${meta.format}`;
    this.chunkQueue = [];
    this.streamPromise = new Promise<void>((resolve, reject) => {
      this.streamResolve = resolve;
      this.streamReject = reject;
    });
  }

  onAudioChunk(chunk: ArrayBuffer): void {
    this.chunkQueue.push(chunk);
  }

  onAudioEnd(): void {
    if (!this.streamResolve) return;

    const chunks = this.chunkQueue;
    this.chunkQueue = [];
    const mime = this.streamMimeType;

    const blob = new Blob(chunks, { type: mime });
    const objectUrl = URL.createObjectURL(blob);
    const audio = new Audio(objectUrl);
    this.audioElement = audio;

    audio.play().then(() => {
      audio.onended = () => {
        URL.revokeObjectURL(objectUrl);
        this.audioElement = null;
        this.streamResolve?.();
        this.streamResolve = null;
        this.streamReject = null;
        this.streamPromise = null;
      };
      audio.onerror = () => {
        URL.revokeObjectURL(objectUrl);
        this.audioElement = null;
        this.streamReject?.(new Error("Audio playback failed"));
        this.streamResolve = null;
        this.streamReject = null;
        this.streamPromise = null;
      };
    }).catch((err) => {
      URL.revokeObjectURL(objectUrl);
      this.audioElement = null;
      this.streamReject?.(err instanceof Error ? err : new Error(String(err)));
      this.streamResolve = null;
      this.streamReject = null;
      this.streamPromise = null;
    });
  }

  waitForStreamEnd(): Promise<void> {
    return this.streamPromise ?? Promise.resolve();
  }

  private stopStream(): void {
    this.chunkQueue = [];
    this.streamReject?.(new Error("Playback stopped"));
    this.streamResolve = null;
    this.streamReject = null;
    this.streamPromise = null;
  }

  stop(): void {
    this.stopStream();
    if (this.audioElement) {
      this.audioElement.pause();
      this.audioElement.currentTime = 0;
      this.audioElement = null;
    }
  }
}
