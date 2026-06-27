// components/ui/gradient-card.tsx
"use client";

import * as React from "react";
import { motion } from "motion/react";
import { ArrowRight } from "lucide-react";

import { cn } from "./utils";

export interface GradientCardProps extends React.HTMLAttributes<HTMLDivElement> {
  /** Hex accent that drives the gradient tint and badge dot. */
  accentColor: string;
  badgeText: string;
  title: string;
  /** Small line under the title (e.g. "60 entries"). */
  subtitle?: string;
  /** Optional CTA row at the bottom. */
  ctaText?: string;
  ctaHref?: string;
  /** Extra content (e.g. a budget burn bar + amounts) rendered in the body. */
  children?: React.ReactNode;
}

/**
 * Themeable gradient card. The gradient + accents derive from `accentColor`
 * over the themed `--card` surface, so it works in light and dark mode.
 */
const GradientCard = React.forwardRef<HTMLDivElement, GradientCardProps>(
  ({ className, accentColor, badgeText, title, subtitle, ctaText, ctaHref, children, onClick, ...props }, ref) => {
    const cardAnimation = {
      rest: { scale: 1, y: 0 },
      hover: { scale: 1.02, y: -3 },
    };

    return (
      <motion.div
        variants={cardAnimation}
        initial="rest"
        whileHover="hover"
        animate="rest"
        className="h-full"
        ref={ref}
      >
        <div
          onClick={onClick}
          className={cn(
            "relative flex flex-col h-full w-full overflow-hidden rounded-2xl border border-border bg-card p-5 shadow-sm transition-shadow duration-300 hover:shadow-lg",
            onClick && "cursor-pointer",
            className,
          )}
          // Layered accent tint over the themed card surface — a diagonal wash
          // plus a soft corner glow give the card more gradient depth.
          style={{
            backgroundImage: `linear-gradient(135deg, ${accentColor}3d 0%, ${accentColor}1f 38%, transparent 72%), radial-gradient(120% 90% at 100% 0%, ${accentColor}29 0%, transparent 55%)`,
          }}
          {...props}
        >
          <div className="relative z-10 flex flex-col h-full">
            {/* Badge */}
            <div className="mb-3 inline-flex items-center gap-2 rounded-full bg-background/60 px-2.5 py-1 text-[11px] font-medium text-foreground/80 backdrop-blur-sm w-fit border border-border/60">
              <span className="h-2 w-2 rounded-full" style={{ backgroundColor: accentColor }} />
              {badgeText}
            </div>

            {/* Title + subtitle */}
            <div>
              <h3 className="text-[22px] font-bold text-foreground tracking-[-0.01em] truncate">{title}</h3>
              {subtitle && <p className="text-[11px] text-muted-foreground mt-0.5">{subtitle}</p>}
            </div>

            {/* Body (financials etc.) */}
            {children && <div className="flex-grow mt-3">{children}</div>}

            {/* CTA */}
            {ctaText && (
              <div className={cn("flex items-center", children ? "mt-4" : "mt-6")}>
                {ctaHref ? (
                  <a href={ctaHref} className="group inline-flex items-center gap-1.5 text-[12px] font-semibold text-foreground">
                    {ctaText}
                    <ArrowRight className="h-3.5 w-3.5 transition-transform duration-300 group-hover:translate-x-1" />
                  </a>
                ) : (
                  <span className="group inline-flex items-center gap-1.5 text-[12px] font-semibold text-foreground">
                    {ctaText}
                    <ArrowRight className="h-3.5 w-3.5 transition-transform duration-300 group-hover:translate-x-1" />
                  </span>
                )}
              </div>
            )}
          </div>
        </div>
      </motion.div>
    );
  },
);
GradientCard.displayName = "GradientCard";

export { GradientCard };
