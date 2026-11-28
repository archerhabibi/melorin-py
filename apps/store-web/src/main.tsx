import { lazy, Suspense } from 'react';
import { createRoot } from 'react-dom/client';
import App from './App.tsx';
import { StoreErrorBoundary } from './ErrorBoundary.tsx';
import '@melorin/web-kit/tokens.css';
import './styles.css';
import { initTheme } from './ui.tsx';

// The bot's account pop-up (Telegram Mini App) lives at /tg/ and is its own tiny screen, loaded only there.
const MiniApp = lazy(() => import('./MiniApp.tsx'));
const inMiniApp = /^\/tg(\/|$)/.test(window.location.pathname);

initTheme();
createRoot(document.getElementById('root')!).render(
  <StoreErrorBoundary>
    {inMiniApp ? (
      <Suspense fallback={null}>
        <MiniApp />
      </Suspense>
    ) : (
      <App />
    )}
  </StoreErrorBoundary>,
);
