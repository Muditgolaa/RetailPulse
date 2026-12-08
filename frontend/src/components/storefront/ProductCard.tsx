import type { CSSProperties } from "react";
import { Link } from "react-router";
import ProductVisual from "./ProductVisual";
import StockBadge from "./StockBadge";
import Button from "../ui/Button";
import ClickSpark from "../bits/ClickSpark";
import SpotlightCard from "../bits/SpotlightCard";
import Skeleton from "../ui/Skeleton";
import { formatPrice } from "../../lib/format";
import { useCart } from "../../store/cart";
import { useTheme } from "../../store/theme";
import { toast } from "../../store/toast";
import type { Product } from "../../types";

export default function ProductCard({ product }: { product: Product }) {
  const add = useCart((s) => s.add);
  const out = product.availability?.status === "OUT_OF_STOCK";
  const dark = useTheme((s) => s.theme) === "dark";

  return (
    <SpotlightCard
      theme={dark ? "dark" : "light"}
      spotlightColor={dark ? "rgba(61, 220, 151, 0.45)" : "rgba(31, 77, 58, 0.35)"}
      // The card's own surface and border follow the site theme instead of React Bits' defaults.
      style={{ "--spotlight-card-surface": "var(--color-surface)", "--spotlight-card-border": "var(--color-line)" } as CSSProperties}
      className="!rounded-xl !p-3 transition-transform duration-300 hover:-translate-y-0.5"
    >
    <article className="group flex h-full flex-col">
      <Link to={`/products/${product.sku}`} className="block overflow-hidden rounded-lg">
        <ProductVisual product={product} className="aspect-[4/3] transition-transform duration-300 group-hover:scale-[1.02]" />
      </Link>
      <div className="mt-4 flex flex-1 flex-col px-1 pb-1">
        <p className="text-xs uppercase tracking-[0.14em] text-ink-soft">{product.category}</p>
        <h3 className="mt-1 font-display text-lg leading-snug">
          <Link to={`/products/${product.sku}`} className="hover:underline">
            {product.name}
          </Link>
        </h3>
        <p className="mt-1 text-sm text-ink-soft">★ {product.rating.toFixed(1)}</p>
        <div className="mt-3 flex items-center justify-between gap-3">
          <span className="tabular text-lg font-semibold">{formatPrice(product.price)}</span>
          <StockBadge availability={product.availability} />
        </div>
        <div className="mt-auto pt-4">
          {out ? (
            <Link to={`/products/${product.sku}`} className="inline-flex h-10 w-full items-center justify-center rounded-md border border-ink/20 text-sm font-medium hover:bg-ivory-deep">
              Check other stores
            </Link>
          ) : (
            <ClickSpark sparkColor={dark ? "#3ddc97" : "#1f4d3a"} sparkCount={10} sparkRadius={22}>
              <Button
                variant="outline"
                className="w-full"
                onClick={() => {
                  add(product);
                  toast.success("Added to cart", product.name);
                }}
              >
                Add to cart
              </Button>
            </ClickSpark>
          )}
        </div>
      </div>
    </article>
    </SpotlightCard>
  );
}

export function ProductCardSkeleton() {
  return (
    <div className="text-ink">
      <Skeleton className="aspect-[4/3] w-full rounded-lg" />
      <Skeleton className="mt-4 h-3 w-1/3" />
      <Skeleton className="mt-2 h-5 w-3/4" />
      <Skeleton className="mt-3 h-5 w-1/2" />
      <Skeleton className="mt-4 h-10 w-full" />
    </div>
  );
}
