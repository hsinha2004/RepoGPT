import React, { Suspense, lazy, useEffect, useRef, useState } from "react";
import {
  useMotionValue,
  useReducedMotion,
  useScroll,
  useSpring,
} from "motion/react";
import { Maximize, Pause, Play, Volume2, VolumeX } from "lucide-react";

// three.js is large: load the 3D laptop only with this section, not with the landing page.
const Laptop3D = lazy(() => import("./Laptop3D"));

// Bump ?v= whenever public/demo.mp4 changes, or browsers keep showing the cached video.
const VIDEO_SRC = "/demo.mp4?v=4";

/** Without WebGL (old devices, blocked GPUs) show the video in a plain frame instead. */
class WebGLBoundary extends React.Component<{
  fallback: React.ReactNode;
  children: React.ReactNode;
}> {
  state = { failed: false };
  static getDerivedStateFromError() {
    return { failed: true };
  }
  render() {
    return this.state.failed ? this.props.fallback : this.props.children;
  }
}

const iconButton =
  "grid size-8 shrink-0 cursor-pointer place-items-center text-[#ffffff] hover:opacity-80";

/*
 * The demo section: the product video on a 3D laptop. The section is tall and the laptop is
 * pinned while it scrolls past, so scrolling opens the lid and turns the laptop from a top-down
 * view to face the reader. The video plays only when asked.
 */
export const DemoSection: React.FC = () => {
  const section = useRef<HTMLElement>(null);
  const reduce = useReducedMotion();
  // The video is drawn on the laptop screen as a texture; the element itself stays hidden.
  const [video, setVideo] = useState<HTMLVideoElement | null>(null);
  const [screen, setScreen] = useState<HTMLDivElement | null>(null);
  const [started, setStarted] = useState(false);
  const [live, setLive] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [muted, setMuted] = useState(false);
  const [time, setTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [failed, setFailed] = useState(false);

  const { scrollYProgress } = useScroll({
    target: section,
    offset: ["start start", "end end"],
  });
  // Wheel scrolling moves in steps; the spring turns them into one continuous motion.
  const smooth = useSpring(scrollYProgress, {
    stiffness: 120,
    damping: 28,
    mass: 0.5,
  });
  const opened = useMotionValue(1); // reduced motion: the laptop is simply open
  const progress = reduce ? opened : smooth;

  // Stop the sound when the reader scrolls on. The controls overlay is created later, with the
  // 3D scene, so it is tracked as state and observed once it exists.
  useEffect(() => {
    if (!screen) return;
    const io = new IntersectionObserver(
      ([entry]) => {
        if (!entry.isIntersecting) video?.pause();
      },
      { threshold: 0.3 },
    );
    io.observe(screen);
    return () => io.disconnect();
  }, [screen, video]);

  // In full screen the hidden element is shown, with the browser's own controls.
  useEffect(() => {
    if (!video) return;
    const sync = () => {
      video.controls = document.fullscreenElement === video;
    };
    document.addEventListener("fullscreenchange", sync);
    return () => document.removeEventListener("fullscreenchange", sync);
  }, [video]);

  const play = () => {
    setStarted(true);
    void video?.play().catch(() => undefined);
  };
  const toggle = () => (video?.paused ? play() : video?.pause());

  const overlay = (
    <div ref={setScreen} className="relative h-full w-full">
      {failed ? (
        <p className="flex h-full items-center justify-center bg-[#000000] px-6 text-center text-sm text-[#bdbdb4]">
          The demo video couldn't be loaded. Try again later, or create an
          account to explore the product.
        </p>
      ) : !started ? (
        <button
          type="button"
          onClick={play}
          data-testid="demo-play-btn"
          className="group absolute inset-0 flex cursor-pointer items-end justify-center pb-[6%]"
        >
          <span className="inline-flex items-center gap-2 bg-[#ffffff] px-3 py-2 text-xs font-semibold text-[#0a0a0a] shadow-[0_6px_20px_rgba(0,0,0,0.25)] transition-transform group-hover:scale-105 sm:gap-2.5 sm:px-5 sm:py-3 sm:text-sm">
            <Play
              aria-hidden="true"
              className="size-4 fill-[#2b2bff] text-[#2b2bff]"
            />
            Play the 1-minute demo
          </span>
        </button>
      ) : (
        <>
          <button
            type="button"
            aria-label={playing ? "Pause the demo" : "Play the demo"}
            onClick={toggle}
            className="absolute inset-0 cursor-pointer"
          />
          <div className="absolute inset-x-0 bottom-0 flex items-center gap-1 bg-[linear-gradient(to_top,rgba(0,0,0,0.7),rgba(0,0,0,0))] px-2 pt-6 pb-1">
            <button
              type="button"
              aria-label={playing ? "Pause" : "Play"}
              onClick={toggle}
              className={iconButton}
            >
              {playing ? (
                <Pause className="size-4" />
              ) : (
                <Play className="size-4" />
              )}
            </button>
            <input
              type="range"
              aria-label="Seek"
              min={0}
              max={duration || 60}
              step={0.1}
              value={time}
              onChange={(e) => {
                if (video) video.currentTime = Number(e.target.value);
              }}
              className="h-1 min-w-0 flex-1 cursor-pointer accent-[#ffffff]"
            />
            <button
              type="button"
              aria-label={muted ? "Unmute" : "Mute"}
              onClick={() => {
                if (video) video.muted = !video.muted;
              }}
              className={iconButton}
            >
              {muted ? (
                <VolumeX className="size-4" />
              ) : (
                <Volume2 className="size-4" />
              )}
            </button>
            <button
              type="button"
              aria-label="Full screen"
              onClick={() =>
                void video?.requestFullscreen?.().catch(() => undefined)
              }
              className={iconButton}
            >
              <Maximize className="size-4" />
            </button>
          </div>
        </>
      )}
    </div>
  );

  return (
    <section
      ref={section}
      id="demo"
      className={`relative border-t-2 border-zinc-950 ${reduce ? "py-20" : "h-[240vh]"}`}
    >
      <video
        ref={setVideo}
        src={VIDEO_SRC}
        preload="none"
        playsInline
        onPlaying={() => {
          setLive(true);
          setPlaying(true);
        }}
        onPause={() => setPlaying(false)}
        onTimeUpdate={(e) => setTime(e.currentTarget.currentTime)}
        onLoadedMetadata={(e) => setDuration(e.currentTarget.duration)}
        onVolumeChange={(e) => setMuted(e.currentTarget.muted)}
        onError={() => started && setFailed(true)}
        data-testid="demo-video-player"
        className="pointer-events-none absolute top-0 left-0 h-px w-px opacity-0 [&:fullscreen]:h-full [&:fullscreen]:w-full [&:fullscreen]:opacity-100"
      />
      <div
        className={`flex flex-col items-center overflow-hidden px-4 sm:px-6 ${
          reduce ? "" : "sticky top-16 h-[calc(100dvh-4rem)] justify-center"
        }`}
      >
        <div className="mx-auto max-w-2xl text-center">
          <h2 className="text-3xl font-semibold text-zinc-950 text-balance sm:text-4xl">
            See it in one minute
          </h2>
          <p className="mt-3 text-lg text-zinc-600 text-pretty">
            Import a repository, ask a question, check the citation, catch a bug
            before it ships.
          </p>
        </div>

        {/* Width follows the viewport height too, so the open laptop always fits on screen. */}
        <div className="relative mt-6 aspect-[3/2] w-full max-w-[min(60rem,calc((100dvh-17rem)*1.5))]">
          <WebGLBoundary
            fallback={
              <div className="flex h-full items-center">
                <video
                  src={VIDEO_SRC}
                  poster="/demo-poster.jpg"
                  preload="none"
                  playsInline
                  controls
                  className="mx-auto aspect-video w-[86%] rounded-[14px] border-[10px] border-[#0d0d0c] bg-[#000000]"
                />
              </div>
            }
          >
            <Suspense
              fallback={
                <div className="flex h-full items-center justify-center">
                  <img
                    src="/demo-poster.jpg"
                    alt=""
                    className="w-[60%] rounded-[10px] opacity-40"
                  />
                </div>
              }
            >
              <Laptop3D
                progress={progress}
                video={video}
                live={live}
                overlay={overlay}
              />
            </Suspense>
          </WebGLBoundary>
        </div>
      </div>
    </section>
  );
};
