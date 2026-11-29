import { useEffect, useState } from 'react';
import { cancelGoogleLink, confirmGoogleLink, fetchGooglePending } from './googleRedirect.ts';
import type { GooglePending, PendingError } from './googleRedirect.ts';

/**
 * First link of a Google account that Google just proved. It names BOTH accounts and asks once, so a link someone else forwarded can
 * never attach a stranger's Google account to a Telegram account silently. Confirming links and signs in; «not mine» (or closing)
 * leaves the visitor a guest.
 */
export default function GoogleConfirm({
  base,
  onConfirmed,
  onDeclined,
  onExpired,
}: {
  base: string;
  onConfirmed: (pair: Record<string, unknown>) => void;
  onDeclined: () => void;
  onExpired: (message: string) => void;
}) {
  const [pending, setPending] = useState<GooglePending | null>(null);
  const [error, setError] = useState('');
  const [working, setWorking] = useState(false);

  useEffect(() => {
    let live = true;
    fetchGooglePending(base)
      .then((p) => live && setPending(p))
      .catch((e: PendingError) => live && onExpired(e.message));
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- runs once when the dialog opens
  }, [base]);

  async function confirm() {
    setWorking(true);
    setError('');
    try {
      onConfirmed(await confirmGoogleLink(base));
    } catch (e) {
      const err = e as PendingError;
      if (err.expired) return onExpired(err.message);
      setError(err.message || 'ادامه ممکن نشد؛ دوباره امتحان کنید.');
      setWorking(false);
    }
  }

  async function decline() {
    setWorking(true);
    await cancelGoogleLink(base);
    onDeclined();
  }

  if (!pending) return <p className="mt-4 text-sm text-muted">در حال بررسی…</p>;
  const tg = pending.telegram;
  const tgLabel = tg.name || (tg.username ? `@${tg.username}` : 'همین حساب تلگرام');
  return (
    <div role="alertdialog" aria-label="تأیید اتصال Google" className="mt-3">
      <p className="text-sm leading-7 text-muted">
        با Google زیر وارد شدید. آیا این حساب Google مال شماست و می‌خواهید به حساب تلگرام زیر وصل شود؟
      </p>
      <dl className="mt-4 space-y-2 rounded-2xl bg-surface2 p-4 text-sm">
        <div className="flex items-baseline justify-between gap-3">
          <dt className="shrink-0 text-muted">Google</dt>
          <dd dir="ltr" className="break-all font-bold">
            {pending.google.email || pending.google.name}
          </dd>
        </div>
        <div className="flex items-baseline justify-between gap-3">
          <dt className="shrink-0 text-muted">تلگرام</dt>
          <dd className="font-bold">
            {tgLabel}
            {tg.name && tg.username ? (
              <span dir="ltr" className="ms-2 text-muted">
                @{tg.username}
              </span>
            ) : null}
          </dd>
        </div>
      </dl>
      <p className="mt-3 text-xs leading-6 text-muted">
        بعد از تأیید، با همین Google هم به همین حساب می‌رسید و موجودی و سفارش‌هایتان در ربات و سایت یکی است.
      </p>
      {error && (
        <p role="alert" className="mt-3 text-sm text-danger">
          {error}
        </p>
      )}
      <button onClick={confirm} disabled={working} className="btn-primary mt-4 w-full">
        بله، این حساب‌ها مال من است
      </button>
      <button onClick={decline} disabled={working} className="btn-soft mt-3 w-full">
        این حساب مال من نیست
      </button>
    </div>
  );
}
