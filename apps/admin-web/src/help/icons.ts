// Icons a guide may name in its `icon` field (tests/help-content.test.js refuses an unknown name).
import type { LucideIcon } from 'lucide-react';
import {
  BookOpen,
  Compass,
  CreditCard,
  Keyboard,
  LifeBuoy,
  ListChecks,
  MailCheck,
  Route,
  Rocket,
  ShieldCheck,
  Store,
  Users,
  Wrench,
} from 'lucide-react';

export const GUIDE_ICONS: Record<string, LucideIcon> = {
  BookOpen,
  Compass,
  CreditCard,
  Keyboard,
  LifeBuoy,
  ListChecks,
  MailCheck,
  Route,
  Rocket,
  ShieldCheck,
  Store,
  Users,
  Wrench,
};
export const guideIcon = (name: string): LucideIcon => GUIDE_ICONS[name] ?? BookOpen;
