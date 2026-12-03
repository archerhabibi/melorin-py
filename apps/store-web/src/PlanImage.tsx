// The picture an admin attached to a product, shown at the top of its package card on the store's main page.
import { useState } from 'react';
import { Sparkles } from 'lucide-react';
import { assetUrl } from './coreApi.ts';

// A card is about 384 px wide on a desktop grid, half the viewport on a tablet, full width on a phone. The API serves the
// same picture twice (800 px "card" and 1600 px "full" WebP), so a normal screen takes the small one and a dense one the big.
const SIZES = '(min-width: 1024px) 384px, (min-width: 768px) 50vw, 100vw';

/**
 * Edge-to-edge picture for a `p-7` card (`-m-7` bleeds it over the padding). The 4:3 box is reserved up front: the grid does
 * not jump when pictures arrive, and the (lazy) pictures below the fold cost nothing until they scroll near.
 *
 * A product without a picture (or one whose file cannot be loaded) never shows a broken-image icon. Next to cards that do
 * have a picture it shows a quiet placeholder of the same size, because grid cards stretch to the tallest one and a bare
 * card would be left with a big empty gap; `reserve` says that some card of the grid has a picture. When no product has a
 * picture nothing is rendered and the store looks exactly as it did before pictures existed.
 */
export function PlanImage({ card, full, reserve }: { card?: string | null; full?: string | null; reserve?: boolean }) {
  const [failed, setFailed] = useState<string | null>(null);
  const src = assetUrl(card);
  if (!src || failed === src)
    return reserve ? (
      <span
        aria-hidden="true"
        data-testid="plan-image-placeholder"
        className="-mx-7 -mt-7 mb-6 grid aspect-[4/3] place-items-center overflow-hidden rounded-t-3xl bg-gradient-to-br from-white/[.09] to-white/[.02] text-current opacity-80"
      >
        <Sparkles size={44} strokeWidth={1.25} className="opacity-25" />
      </span>
    ) : null;
  const big = assetUrl(full);
  return (
    <span className="-mx-7 -mt-7 mb-6 block aspect-[4/3] overflow-hidden rounded-t-3xl bg-white/10">
      <img
        src={src}
        srcSet={big ? `${src} 800w, ${big} 1600w` : undefined}
        sizes={big ? SIZES : undefined}
        alt=""
        width={800}
        height={600}
        loading="lazy"
        decoding="async"
        onError={() => setFailed(src)}
        className="h-full w-full object-cover transition duration-500 group-hover:scale-105"
      />
    </span>
  );
}
