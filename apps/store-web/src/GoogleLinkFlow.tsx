// The one place that runs «connect Google to this account» on the site: ask -> working -> (confirm) -> done. The dialog the bot's
// «🌐 حساب من در سایت» button lands on and the profile card both render this, so a Google account that already holds a shop profile
// is settled the same way everywhere (the customer says whether both are theirs, right there). Core decides everything; see googleLink.ts.
import { useState, type ReactNode } from 'react';
import { Loader2 } from 'lucide-react';
import {
  confirmGoogleConflict,
  linkGoogle,
  rejectGoogleConflict,
  type ConfirmResult,
  type GoogleLinkResult,
} from './googleLink.ts';
import { GoogleSignInButton } from './GoogleSignIn.tsx';

export type GoogleLinked = { merged: boolean; consolidation?: 'none' | 'requested' | 'running' };

type Props = {
  coreFetch: (path: string, init?: RequestInit) => Promise<Response>;
  onLinked: (info: GoogleLinked) => void;
  /** The empty account that was signed in got folded into the real one: the same credential signs the person into the kept account. */
  onRelogin: (idToken: string) => void;
  /** The customer said the other account is not theirs. */
  onRejected?: () => void;
  /** Text above the Google button. */
  intro: ReactNode;
  /** Extra controls under the button (the dialog adds «بعداً»). */
  children?: ReactNode;
};

const OFFLINE = 'ارتباط با سرور برقرار نشد.';

export default function GoogleLinkFlow({ coreFetch, onLinked, onRelogin, onRejected, intro, children }: Props) {
  // ask -> working -> done | confirm (the Google account has its own profile: the customer says whether both are theirs) | error (back to ask)
  const [step, setStep] = useState<'ask' | 'working' | 'confirm'>('ask');
  const [operationId, setOperationId] = useState('');
  const [message, setMessage] = useState('');

  async function onCredential(idToken: string) {
    setStep('working');
    setMessage('');
    const res = await linkGoogle(coreFetch, idToken).catch(
      () => ({ kind: 'error', message: OFFLINE }) as GoogleLinkResult,
    );
    if (res.kind === 'linked') return onLinked({ merged: res.merged });
    if (res.kind === 'relogin') return onRelogin(idToken);
    if (res.kind === 'confirm') {
      setOperationId(res.operationId);
      return setStep('confirm');
    }
    setMessage(res.message);
    setStep('ask');
  }
  async function confirm() {
    setStep('working');
    const res = await confirmGoogleConflict(coreFetch, operationId).catch(
      () => ({ kind: 'error', message: OFFLINE }) as ConfirmResult,
    );
    if (res.kind === 'done') return onLinked({ merged: true, consolidation: res.consolidation });
    setMessage(
      res.kind === 'choose-telegram'
        ? 'هر دو حساب یک تلگرام فعال دارند. از «داشبورد › اتصال حساب‌ها» ادامه دهید تا انتخاب کنید کدام بماند.'
        : res.message,
    );
    setStep('confirm');
  }
  async function reject() {
    setStep('working');
    await rejectGoogleConflict(coreFetch, operationId).catch(() => false);
    setOperationId('');
    setMessage('');
    setStep('ask');
    onRejected?.();
  }

  if (operationId)
    return (
      <div role="alertdialog" aria-label="تأیید اتصال دو حساب">
        <p className="mt-2 text-sm font-bold leading-7">این حساب Google قبلاً در فروشگاه حساب دیگری داشته است.</p>
        <p className="mt-1 text-sm leading-7 text-muted">
          اگر هر دو حساب مال خود شماست، تأیید کنید تا یکی شوند و سفارش‌ها و اکانت‌های قبلی‌تان هم اینجا بیاید. اگر مال
          شما نیست، رد کنید.
        </p>
        {message && (
          <p role="alert" className="mt-3 text-sm text-coral">
            {message}
          </p>
        )}
        <button onClick={confirm} disabled={step === 'working'} className="btn-primary mt-4 w-full">
          بله، هر دو حساب مال من است
        </button>
        <button onClick={reject} disabled={step === 'working'} className="btn-soft mt-3 w-full">
          نه، مال من نیست
        </button>
      </div>
    );
  return (
    <div>
      <p className="mt-2 text-sm leading-7 text-muted">{intro}</p>
      {message && (
        <p role="alert" className="mt-3 text-sm text-coral">
          {message}
        </p>
      )}
      {step === 'working' ? (
        <p role="status" className="mt-4 flex items-center justify-center gap-2 text-sm text-muted">
          <Loader2 size={16} className="animate-spin" /> در حال اتصال…
        </p>
      ) : (
        <GoogleSignInButton onCredential={onCredential} text="continue_with" className="mt-4" />
      )}
      {children}
    </div>
  );
}
