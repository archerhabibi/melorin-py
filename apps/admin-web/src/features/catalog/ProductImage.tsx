import { useRef, useState } from 'react';
import type { DragEvent } from 'react';
import { ImagePlus, RotateCcw, Trash2, Upload, Zap } from 'lucide-react';
import { tint } from '../../shared/kit.tsx';
import { IMAGE_ACCEPT, checkImageFile, checkImageSides, readPreview } from './productImage.ts';
import type { ImagePreview } from './productImage.ts';

/** What the admin did to the picture inside the drawer; it is applied when the drawer is saved, like every other field. */
export interface ImageChange {
  file: File | null;
  preview: ImagePreview | null;
  remove: boolean;
}
export const NO_IMAGE_CHANGE: ImageChange = { file: null, preview: null, remove: false };
export const imageChanged = (c: ImageChange) => !!c.file || c.remove;

/** Product picture editor: the picture as the store shows it (4:3 card crop), choose / replace / remove. */
export function ProductImage({
  current,
  name,
  edit,
  change,
  onChange,
}: {
  current?: string | null;
  name?: string;
  edit?: boolean;
  change: ImageChange;
  onChange: (c: ImageChange) => void;
}) {
  const input = useRef<HTMLInputElement>(null);
  const [error, setError] = useState('');
  const [over, setOver] = useState(false);
  const shown = change.preview?.url ?? (change.remove ? null : current);
  const applied = edit ? 'ذخیره تغییرات' : 'ساخت محصول';

  const pick = async (file: File | undefined) => {
    if (!file) return;
    const bad = checkImageFile(file);
    if (bad) return setError(bad);
    try {
      const preview = await readPreview(file);
      const small = checkImageSides(preview.width, preview.height, file.type);
      if (small) return setError(small);
      setError('');
      onChange({ file, preview, remove: false });
    } catch {
      setError('فایل، تصویر معتبری نیست یا خراب است.');
    }
  };
  const drop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    void pick(e.dataTransfer.files?.[0]);
  };

  return (
    <div className="grid gap-4 sm:grid-cols-[minmax(0,15rem)_1fr] sm:items-start">
      <div
        onDragOver={(e) => {
          e.preventDefault();
          setOver(true);
        }}
        onDragLeave={() => setOver(false)}
        onDrop={drop}
        className={`relative aspect-[4/3] w-full overflow-hidden rounded-2xl border border-dashed bg-[var(--bg2,transparent)] ${over ? 'border-[var(--ac)]' : 'border-[var(--ln)]'}`}
      >
        {shown ? (
          <img
            src={shown}
            alt={name ? `تصویر ${name}` : 'پیش‌نمایش تصویر محصول'}
            decoding="async"
            className="h-full w-full object-cover"
          />
        ) : (
          <button
            type="button"
            onClick={() => input.current?.click()}
            className="grid h-full w-full place-items-center text-[var(--mu)]"
          >
            <span className="grid justify-items-center gap-1.5 text-xs font-bold">
              <ImagePlus size={26} />
              تصویر را اینجا بیندازید
            </span>
          </button>
        )}
      </div>
      <div className="space-y-3">
        <input
          ref={input}
          type="file"
          hidden
          accept={IMAGE_ACCEPT}
          aria-label="فایل تصویر محصول"
          onChange={(e) => {
            void pick(e.target.files?.[0]);
            e.target.value = ''; // the same file can be picked again after a cancel
          }}
        />
        <div className="flex flex-wrap gap-2">
          <button type="button" className="btn btn-g" onClick={() => input.current?.click()}>
            <Upload size={14} />
            {shown ? 'تغییر تصویر' : 'انتخاب تصویر'}
          </button>
          {change.file ? (
            <button type="button" className="btn btn-g" onClick={() => onChange(NO_IMAGE_CHANGE)}>
              <RotateCcw size={14} />
              انصراف از تصویر جدید
            </button>
          ) : change.remove ? (
            <button type="button" className="btn btn-g" onClick={() => onChange(NO_IMAGE_CHANGE)}>
              <RotateCcw size={14} />
              بازگرداندن تصویر
            </button>
          ) : (
            current && (
              <button
                type="button"
                className="btn btn-g !text-[var(--bd)]"
                onClick={() => onChange({ file: null, preview: null, remove: true })}
              >
                <Trash2 size={14} />
                حذف تصویر
              </button>
            )
          )}
        </div>
        {error && (
          <p role="alert" className="text-xs font-bold text-[var(--bd)]">
            {error}
          </p>
        )}
        {change.file && (
          <p className="text-xs leading-6 text-[var(--wn,var(--mu))]">
            تصویر جدید انتخاب شد؛ با «{applied}» در فروشگاه نمایش داده می‌شود.
          </p>
        )}
        {change.remove && (
          <p className="text-xs leading-6 text-[var(--wn,var(--mu))]">تصویر با «{applied}» حذف می‌شود.</p>
        )}
      </div>
    </div>
  );
}

/** The picture of a product in lists, or the plan icon when it has none (or the file cannot be loaded). */
export function ProductThumb({
  p,
  size = 48,
  warn,
}: {
  p: { image_url?: string | null };
  size?: 40 | 48 | 56;
  warn?: boolean;
}) {
  const [failed, setFailed] = useState<string | null>(null);
  const box = size === 56 ? 'h-14 w-14' : size === 48 ? 'h-12 w-12' : 'h-10 w-10';
  if (p.image_url && failed !== p.image_url)
    return (
      <img
        src={p.image_url}
        alt=""
        loading="lazy"
        decoding="async"
        width={size}
        height={size}
        onError={() => setFailed(p.image_url ?? null)}
        className={`${box} shrink-0 rounded-xl object-cover ring-1 ring-[var(--ln)]`}
      />
    );
  return (
    <span className={`tile ${box}`} style={tint(warn ? 'wn' : 'ok')}>
      <Zap size={size === 40 ? 18 : 22} />
    </span>
  );
}
