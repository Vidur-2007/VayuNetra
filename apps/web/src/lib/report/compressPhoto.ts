// Client-side photo compression (D6) before the report is submitted.
import imageCompression from 'browser-image-compression';

export async function compressPhoto(file: File): Promise<File> {
  try {
    return await imageCompression(file, { maxSizeMB: 1, maxWidthOrHeight: 1600, useWebWorker: true });
  } catch {
    return file; // compression is a nicety; never block a report on it failing
  }
}
