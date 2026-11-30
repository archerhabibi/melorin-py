// A tiny menu + content for the help-engine tests (the real content is checked by tests/help-content.test.js).
import { CreditCard, Package } from 'lucide-react';

export const NAV = {
  groups: [
    [
      'فروش',
      [
        ['سفارش‌ها', Package, 'orders'],
        ['پرداخت‌ها', CreditCard, 'payments'],
      ],
    ],
  ],
  flat: [
    ['سفارش‌ها', Package, 'orders'],
    ['پرداخت‌ها', CreditCard, 'payments'],
  ],
};

export const orders = {
  slug: 'orders',
  section: 'سفارش‌ها',
  summary: 'پیگیری سفارش مشتری از پرداخت تا تحویل اکانت.',
  intro: [{ kind: 'p', text: 'هر خرید یک سفارش می‌سازد. برای پول به [[payments]] نگاه کنید.' }],
  tasks: [
    {
      id: 'retry-provision',
      title: 'سفارش گیرکرده را دوباره بسازید',
      steps: ['سفارش را باز کنید.', 'روی «ساخت دوباره» بزنید.'],
      note: 'اگر باز هم ناموفق بود، [[payments#receipts|رسید]] را بررسی کنید.',
    },
  ],
  faq: [{ q: 'چرا سفارشم در انتظار است؟', a: 'هنوز پرداخت تأیید نشده است.' }],
  pitfalls: ['سفارش تکمیل‌شده را لغو نکنید.'],
  keywords: ['order', 'خرید'],
};

export const payments = {
  slug: 'payments',
  section: 'پرداخت‌ها',
  summary: 'تراکنش‌ها، رسیدها و درگاه‌ها.',
  intro: [{ kind: 'p', text: 'همه‌ی پول‌هایی که وارد می‌شود اینجاست.' }],
  tabs: [
    {
      id: 'transactions',
      title: 'تراکنش‌ها',
      summary: 'تراکنش‌های ثبت‌شده.',
      blocks: [
        {
          kind: 'statuses',
          items: [
            { name: 'موفق', tone: 'ok', desc: 'پول رسیده است.' },
            { name: 'ناموفق', tone: 'bd', desc: 'پرداخت انجام نشد.' },
          ],
        },
      ],
    },
    {
      id: 'receipts',
      title: 'رسیدها',
      summary: 'بررسی رسید کارت‌به‌کارت.',
      blocks: [{ kind: 'p', text: 'رسید را با «تأیید» یا «رد» تعیین تکلیف کنید.' }],
      tasks: [
        { id: 'approve-receipt', title: 'رسید را تأیید کنید', steps: ['رسید را باز کنید.', 'روی «تأیید» بزنید.'] },
      ],
      keywords: ['receipt'],
    },
  ],
  tasks: [{ id: 'refund', title: 'استرداد وجه', steps: ['تراکنش را باز کنید.', 'روی «استرداد» بزنید.'] }],
  related: ['orders'],
};

export const guide = {
  slug: 'getting-started',
  title: 'شروع سریع',
  summary: 'اولین قدم‌ها در پنل.',
  icon: 'Rocket',
  blocks: [{ kind: 'steps', items: ['وارد شوید.', 'به [[orders]] بروید.'] }],
};

export const glossary = [
  { term: 'رسید', en: 'receipt', def: 'تصویر پرداخت کارت‌به‌کارت؛ بخش [[payments#receipts]].', see: ['payments'] },
];

export const MODS = [{ topics: [orders, payments], guides: [guide], glossary }];
