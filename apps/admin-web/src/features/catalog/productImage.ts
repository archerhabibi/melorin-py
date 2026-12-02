// Product picture rules shared by the picker and its tests. The API is the authority (apps/api/melorin/core/imaging.py):
// it decodes the file, bounds the pixels, strips metadata and builds the WebP renditions. These checks only tell the admin
// early - before an upload - what the server would refuse anyway, so a wrong file never costs a round trip.
import { num } from '../../shared/kit.tsx';

export const IMAGE_MAX_BYTES = 5 * 1024 * 1024; // melorin.core.config max_upload_bytes
export const IMAGE_MIN_SIDE = 200; // imaging.MIN_SIDE
export const IMAGE_ACCEPT = 'image/jpeg,image/png,image/webp';
const TYPES = new Set(IMAGE_ACCEPT.split(','));

/** '' when the file may be uploaded, otherwise the reason (Persian, shown to the admin). */
export function checkImageFile(file: { type: string; size: number }): string {
  if (!TYPES.has(file.type)) return 'فقط تصویر JPG، PNG یا WebP مجاز است.';
  if (file.size === 0) return 'فایل خالی است.';
  if (file.size > IMAGE_MAX_BYTES)
    return `حجم تصویر زیاد است (حداکثر ${num(IMAGE_MAX_BYTES / (1024 * 1024))} مگابایت).`;
  return '';
}

/** '' when both sides are long enough for a sharp store card. */
export function checkImageSides(width: number, height: number): string {
  return Math.min(width, height) < IMAGE_MIN_SIDE
    ? `تصویر خیلی کوچک است؛ هر ضلع باید دست‌کم ${num(IMAGE_MIN_SIDE)} پیکسل باشد.`
    : '';
}

export interface ImagePreview {
  /** A data: URL (the admin panel's CSP allows `data:` images but not `blob:`). */
  url: string;
  width: number;
  height: number;
}

/** Decode the picked file in the browser: gives the preview and the real pixel size. Rejects when it is not a readable image. */
export function readPreview(file: File): Promise<ImagePreview> {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(new Error('unreadable'));
    reader.onload = () => {
      const url = String(reader.result);
      const img = new Image();
      img.onerror = () => reject(new Error('unreadable'));
      img.onload = () => resolve({ url, width: img.naturalWidth, height: img.naturalHeight });
      img.src = url;
    };
    reader.readAsDataURL(file);
  });
}
