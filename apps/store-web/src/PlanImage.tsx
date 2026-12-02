// The picture an admin attached to a product, shown at the top of its package card on the store's main page.
import { useState } from 'react';
import { assetUrl } from './coreApi.ts';

// A card is about 384 px wide on a desktop grid, half the viewport on a tablet, full width on a phone. The API serves the
// same picture twice (800 px "card" and 1600 px "full" WebP), so a normal screen takes the small one and a dense one the big.
const SIZES = '(min-width: 1024px) 384px, (min-width: 768px) 50vw, 100vw';

/**
 * Edge-to-edge picture for a `p-7` card (`-m-7` bleeds it over the padding). Nothing is rendered when the product has no
 * picture or the file cannot be loaded, so a card never shows a broken-image icon. The 4:3 box is reserved up front: the
 * grid does not jump when pictures arrive, and the (lazy) pictures below the fold cost nothing until they scroll near.
 */
export function PlanImage({ card, full }: { card?: string | null; full?: string | null }) {
  const [failed, setFailed] = useState<string | null>(null);
  const src = assetUrl(card);
  if (!src || failed === src) return null;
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
