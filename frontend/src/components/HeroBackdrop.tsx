/* Static hero backdrop — Batch 17 (2026-11-30) made the landing hero
   fully static for Mobile Performance 90+: the WebGL compass canvas
   (HeroScene, three.js + @react-three/fiber) was removed — it was the
   binding constraint (Mobile TBT 2,600 ms, Performance 71). What remains
   is the poster's still frame: the same SVG compass that was already the
   hero's first paint, plus the soft glow. No canvas, no animation loop,
   no pointer parallax, no observers, no timers. HeroPoster is pure SVG;
   the headline copy stays in the DOM, never in the art. */
import HeroPoster from './HeroPoster';

export default function HeroBackdrop() {
  return (
    <div className="pointer-events-none absolute inset-0 z-0" aria-hidden>
      {/* Soft glow behind the poster (same as the old hero). */}
      <div
        className="absolute left-1/2 top-0 h-[300px] w-[600px] -translate-x-1/2 rounded-full blur-3xl"
        style={{
          background:
            'radial-gradient(600px circle at 50% 0%, color-mix(in oklch, var(--primary) 10%, transparent), transparent)',
        }}
      />
      {/* Compass layer: faint, centre masked out so no ring crosses the
          heading text; the outer ring arc stays visible around the copy. */}
      <div
        className="absolute inset-x-0 top-0 h-[480px] opacity-10 md:h-[600px]"
        style={{
          maskImage:
            'radial-gradient(closest-side, transparent 0%, transparent 40%, black 75%, black 100%)',
          WebkitMaskImage:
            'radial-gradient(closest-side, transparent 0%, transparent 40%, black 75%, black 100%)',
        }}
      >
        <div
          className="absolute inset-0"
          style={{
            maskImage: 'linear-gradient(to bottom, black 55%, transparent 98%)',
            WebkitMaskImage: 'linear-gradient(to bottom, black 55%, transparent 98%)',
          }}
        >
          <HeroPoster />
        </div>
      </div>
    </div>
  );
}
