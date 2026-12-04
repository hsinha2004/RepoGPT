import React, { useEffect, useRef, useState } from "react";
import { motion, useInView, useReducedMotion, useScroll, useTransform } from "motion/react";
import { Play } from "lucide-react";

// Bump ?v= whenever public/demo.mp4 changes, or browsers keep showing the cached video.
const VIDEO_SRC = "/demo.mp4?v=4";

/*
 * The demo section: the product video on a CSS 3D laptop. The section is tall and the laptop is
 * pinned while it scrolls past, so scrolling opens the lid and turns the laptop from a top-down
 * view to face the reader. The video plays only when asked. Metal and bezel colours are fixed hex:
 * a laptop is the same colour in light and dark mode.
 */
export const DemoSection: React.FC = () => {
  const section = useRef<HTMLElement>(null);
  const screen = useRef<HTMLDivElement>(null);
  const video = useRef<HTMLVideoElement>(null);
  const reduce = useReducedMotion();
  const [started, setStarted] = useState(false);
  const [failed, setFailed] = useState(false);

  const { scrollYProgress } = useScroll({ target: section, offset: ["start start", "end end"] });
  // Negative angles tip toward the reader: lid -88 lies closed on the deck, tilt < 0 looks from above.
  const lid = useTransform(scrollYProgress, [0.05, 0.6], [-88, 0]); // -88, not -90: rests just above the deck instead of flickering through it
  const tilt = useTransform(scrollYProgress, [0, 0.6], [-58, -10]);
  const scale = useTransform(scrollYProgress, [0, 0.6], [0.72, 1]);

  // Stop the sound when the reader scrolls on.
  const inView = useInView(screen, { amount: 0.3 });
  useEffect(() => {
    if (!inView) video.current?.pause();
  }, [inView]);

  const play = () => {
    setStarted(true);
    void video.current?.play().catch(() => undefined);
  };

  return (
    <section
      ref={section}
      id="demo"
      className={`relative border-t-2 border-zinc-950 ${reduce ? "py-20" : "h-[240vh]"}`}
    >
      <div
        className={`flex flex-col items-center overflow-hidden px-4 sm:px-6 ${
          reduce ? "" : "sticky top-16 h-[calc(100dvh-4rem)] justify-center"
        }`}
      >
        <div className="mx-auto max-w-2xl text-center">
          <h2 className="text-3xl font-semibold text-zinc-950 text-balance sm:text-4xl">See it in one minute</h2>
          <p className="mt-3 text-lg text-zinc-600 text-pretty">
            Import a repository, ask a question, check the citation, catch a bug before it ships.
          </p>
        </div>

        {/* Width follows the viewport height too, so the open laptop always fits on screen. */}
        <div className="mt-10 mb-[6vh] w-full max-w-[min(56rem,calc((100dvh-20rem)*1.45))] [perspective:2400px]">
          <motion.div
            style={reduce ? { rotateX: -10 } : { rotateX: tilt, scale }}
            className="relative mx-auto w-[88%] [transform-style:preserve-3d]"
          >
            {/* Lid: hinged at its bottom edge. */}
            <motion.div
              style={reduce ? undefined : { rotateX: lid }}
              className="relative origin-bottom [transform-style:preserve-3d]"
            >
              <div className="rounded-t-[18px] bg-[#0d0d0c] p-[2.2%] pb-[3%] ring-1 ring-[#33332f] [backface-visibility:hidden]">
                <div ref={screen} className="relative aspect-video overflow-hidden rounded-[4px] bg-black">
                  {failed ? (
                    <p className="flex h-full items-center justify-center px-6 text-center text-sm text-[#bdbdb4]">
                      The demo video couldn't be loaded. Try again later, or create an account to explore the
                      product.
                    </p>
                  ) : (
                    <video
                      ref={video}
                      src={VIDEO_SRC}
                      poster="/demo-poster.jpg"
                      preload="none"
                      playsInline
                      controls={started}
                      onError={() => started && setFailed(true)}
                      data-testid="demo-video-player"
                      className="h-full w-full object-cover"
                    />
                  )}
                  {!started && !failed && (
                    <button
                      type="button"
                      onClick={play}
                      data-testid="demo-play-btn"
                      className="group absolute inset-0 flex cursor-pointer items-end justify-center bg-black/10 pb-[3%] sm:pb-[7%] transition-colors hover:bg-black/0"
                    >
                      <span className="inline-flex items-center gap-2 bg-[#ffffff] px-3 py-2 text-xs font-semibold sm:gap-2.5 sm:px-5 sm:py-3 sm:text-sm text-[#0a0a0a] transition-transform group-hover:scale-105">
                        <Play aria-hidden="true" className="size-4 fill-[#2b2bff] text-[#2b2bff]" />
                        Play the 1-minute demo
                      </span>
                    </button>
                  )}
                </div>
              </div>
              {/* Back of the lid: what you see while the laptop is closed. */}
              <div className="absolute inset-0 flex items-center justify-center rounded-t-[18px] bg-[#c4c4bd] [backface-visibility:hidden] [transform:rotateX(180deg)]">
                <img src="/logo-mark-64.png" alt="" className="size-12 opacity-80" />
              </div>
            </motion.div>

            {/* Deck: lies flat, reaching toward the reader from the hinge. */}
            <div
              aria-hidden="true"
              className="absolute top-full -left-[4%] h-[62%] w-[108%] origin-top rounded-b-[14px] bg-[#cfcfc8] [transform-style:preserve-3d] [transform:rotateX(90deg)]"
            >
              <div className="mx-auto mt-[4%] h-[52%] w-[84%] rounded-[6px] bg-[#2a2a27]" />
              <div className="mx-auto mt-[4%] h-[30%] w-[34%] rounded-[6px] bg-[#bdbdb6]" />
              {/* Front edge: the base's thickness, hanging down from its near end. */}
              <div className="absolute bottom-0 left-0 h-[14px] w-full origin-bottom rounded-b-[12px] bg-[#a3a39c] [transform:rotateX(90deg)]" />
            </div>
          </motion.div>
        </div>
      </div>
    </section>
  );
};
