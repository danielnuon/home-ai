/** @file Writes the one kind of recording the server reads: 16-bit mono PCM in a WAV file. */

/** Samples a second: what speech recognition works with, and small. */
export const RATE = 16_000;
const HEADER = 44;

/** A WAV file of the samples, which run from -1 to 1. */
export function encodeWav(samples: Float32Array, rate = RATE): Uint8Array {
  const file = new DataView(new ArrayBuffer(HEADER + samples.length * 2));
  const mark = (at: number, text: string) =>
    [...text].forEach((char, index) => file.setUint8(at + index, char.charCodeAt(0)));
  mark(0, "RIFF");
  file.setUint32(4, file.byteLength - 8, true);
  mark(8, "WAVEfmt ");
  file.setUint32(16, 16, true);
  file.setUint16(20, 1, true);
  file.setUint16(22, 1, true);
  file.setUint32(24, rate, true);
  file.setUint32(28, rate * 2, true);
  file.setUint16(32, 2, true);
  file.setUint16(34, 16, true);
  mark(36, "data");
  file.setUint32(40, samples.length * 2, true);
  samples.forEach((sample, index) => {
    const level = Math.max(-1, Math.min(1, sample));
    file.setInt16(HEADER + index * 2, Math.round(level * 0x7fff), true);
  });
  return new Uint8Array(file.buffer);
}

/** Bytes as base64, in parts so that a long recording doesn't overflow the call stack. */
export function toBase64(bytes: Uint8Array): string {
  const PART = 0x8000;
  let text = "";
  for (let at = 0; at < bytes.length; at += PART) {
    text += String.fromCharCode(...bytes.subarray(at, at + PART));
  }
  return btoa(text);
}
