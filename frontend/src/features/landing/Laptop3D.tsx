import React, {
  useEffect,
  useLayoutEffect,
  useMemo,
  useRef,
  useState,
} from "react";
import { Canvas, useFrame, useThree } from "@react-three/fiber";
import {
  ContactShadows,
  Environment,
  Lightformer,
  useTexture,
} from "@react-three/drei";
import * as THREE from "three";
import type { MotionValue } from "motion/react";

/*
 * A MacBook-style laptop built from geometry (no model file to download or license): rounded,
 * bevelled aluminium slabs, a keyboard, trackpad, speaker grilles and hinge, lit by a studio
 * environment. The video plays on the screen as a texture; its controls are a 2D overlay placed on
 * the screen's projected box. (A DOM element placed in 3D with CSS transforms was painted offset
 * in Chromium at narrow widths.) Scroll progress (0..1) drives the motion: seen from above while
 * closed, then the lid opens and the laptop turns to face the reader.
 */

// Scene units are roughly decimetres: a 14-inch MacBook is ~31 x 22 cm.
const W = 3.04; // width
const D = 2.12; // base depth
const T = 0.1; // base thickness
const H = D - 0.07; // lid height: closed, it covers the base to its front edge
const LT = 0.045; // lid thickness
const DW = 2.88; // display width (16:9, the video's shape)
const DH = (DW * 9) / 16;
const DISPLAY_Y = H - 0.17 - DH / 2; // black glass around it, a little more below

const ALUMINIUM = new THREE.MeshStandardMaterial({
  color: "#d6d7da",
  metalness: 0.8,
  roughness: 0.3,
});

function roundedRect(w: number, h: number, r: number): THREE.Shape {
  const x = -w / 2;
  const y = -h / 2;
  const s = new THREE.Shape();
  s.moveTo(x + r, y);
  s.lineTo(x + w - r, y);
  s.quadraticCurveTo(x + w, y, x + w, y + r);
  s.lineTo(x + w, y + h - r);
  s.quadraticCurveTo(x + w, y + h, x + w - r, y + h);
  s.lineTo(x + r, y + h);
  s.quadraticCurveTo(x, y + h, x, y + h - r);
  s.lineTo(x, y + r);
  s.quadraticCurveTo(x, y, x + r, y);
  return s;
}

/** A rounded slab w x h, t thick along z, centred on the origin, with softly bevelled edges. */
function slab(
  w: number,
  h: number,
  t: number,
  r: number,
): THREE.ExtrudeGeometry {
  const b = Math.min(0.022, t / 2.5);
  // Three grows the outline by the bevel size, so shrink the shape by it first.
  const g = new THREE.ExtrudeGeometry(
    roundedRect(w - 2 * b, h - 2 * b, r - b),
    {
      depth: t - 2 * b,
      bevelEnabled: true,
      bevelThickness: b,
      bevelSize: b,
      bevelSegments: 6,
      curveSegments: 24,
    },
  );
  g.translate(0, 0, -(t - 2 * b) / 2);
  return g;
}

function flat(w: number, h: number, r: number): THREE.ShapeGeometry {
  return new THREE.ShapeGeometry(roundedRect(w, h, r), 16);
}

function grilleTexture(): THREE.CanvasTexture {
  const c = document.createElement("canvas");
  c.width = 64;
  c.height = 384;
  const ctx = c.getContext("2d")!;
  ctx.fillStyle = "#3c3d40";
  for (let y = 6; y < c.height; y += 12) {
    for (let x = 6 + ((y / 12) % 2) * 6; x < c.width; x += 12) {
      ctx.beginPath();
      ctx.arc(x, y, 2.2, 0, Math.PI * 2);
      ctx.fill();
    }
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  return tex;
}

// Keyboard: a short function row, four letter rows, then a bottom row around a wide spacebar.
const KEY_GAP = 0.022;
const KEYS_W = 2.44;
const KEY_W = (KEYS_W - 13 * KEY_GAP) / 14;
const ROWS = [0.085, 0.15, 0.15, 0.15, 0.15, 0.15];
const WELL_D = ROWS.reduce((a, b) => a + b, 0) + KEY_GAP * (ROWS.length + 1);
const WELL_Z = -D / 2 + 0.15 + WELL_D / 2;
const TRACKPAD = { w: 1.3, d: 0.68, z: D / 2 - 0.1 - 0.34 };

// Built once: this module only loads with the demo section.
const GEO = {
  base: slab(W, D, T, 0.16),
  lid: slab(W, H, LT, 0.16),
  bezel: flat(W - 0.05, H - 0.05, 0.14),
  well: flat(KEYS_W + 0.07, WELL_D, 0.03),
  groove: flat(TRACKPAD.w + 0.012, TRACKPAD.d + 0.012, 0.07),
  pad: flat(TRACKPAD.w, TRACKPAD.d, 0.065),
};

function keyLayout(): { x: number; z: number; w: number; d: number }[] {
  const keys: { x: number; z: number; w: number; d: number }[] = [];
  let z = WELL_Z - WELL_D / 2 + KEY_GAP;
  ROWS.forEach((d, row) => {
    const spans =
      row === ROWS.length - 1
        ? [1, 1, 1, 1, 6, 1, 1, 1, 1]
        : Array<number>(14).fill(1);
    let x = -KEYS_W / 2;
    for (const span of spans) {
      const w = span * KEY_W + (span - 1) * KEY_GAP;
      keys.push({ x: x + w / 2, z: z + d / 2, w, d });
      x += w + KEY_GAP;
    }
    z += d + KEY_GAP;
  });
  return keys;
}

function Keyboard() {
  const ref = useRef<THREE.InstancedMesh>(null);
  const keys = useMemo(keyLayout, []);
  useLayoutEffect(() => {
    const m = new THREE.Matrix4();
    keys.forEach((k, i) => {
      m.compose(
        new THREE.Vector3(k.x, T + 0.008, k.z),
        new THREE.Quaternion(),
        new THREE.Vector3(k.w, 0.014, k.d),
      );
      ref.current!.setMatrixAt(i, m);
    });
    ref.current!.instanceMatrix.needsUpdate = true;
  }, [keys]);
  return (
    <>
      <mesh
        geometry={GEO.well}
        position={[0, T + 0.001, WELL_Z]}
        rotation-x={-Math.PI / 2}
      >
        <meshStandardMaterial color="#0b0b0c" roughness={0.85} />
      </mesh>
      <instancedMesh ref={ref} args={[undefined, undefined, keys.length]}>
        <boxGeometry />
        <meshStandardMaterial color="#121314" roughness={0.75} />
      </instancedMesh>
    </>
  );
}

function Base() {
  const grille = useMemo(grilleTexture, []);
  return (
    <group>
      <mesh
        geometry={GEO.base}
        material={ALUMINIUM}
        rotation-x={-Math.PI / 2}
        position-y={T / 2}
      />
      <Keyboard />
      {[-1, 1].map((side) => (
        <mesh
          key={side}
          position={[side * (KEYS_W / 2 + 0.17), T + 0.0012, WELL_Z]}
          rotation-x={-Math.PI / 2}
        >
          <planeGeometry args={[0.2, WELL_D]} />
          <meshStandardMaterial map={grille} transparent roughness={0.6} />
        </mesh>
      ))}
      {/* Trackpad: a thin dark groove around a slightly glossier glass pad. */}
      <mesh
        geometry={GEO.groove}
        position={[0, T + 0.001, TRACKPAD.z]}
        rotation-x={-Math.PI / 2}
      >
        <meshStandardMaterial color="#9fa1a5" metalness={0.6} roughness={0.4} />
      </mesh>
      <mesh
        geometry={GEO.pad}
        position={[0, T + 0.0018, TRACKPAD.z]}
        rotation-x={-Math.PI / 2}
      >
        <meshStandardMaterial
          color="#d3d4d7"
          metalness={0.75}
          roughness={0.22}
        />
      </mesh>
      {/* Hinge: tucked under the back of the lid, in a darker aluminium. */}
      <mesh position={[0, T + 0.012, -D / 2 + 0.05]} rotation-z={Math.PI / 2}>
        <cylinderGeometry args={[0.028, 0.028, W * 0.74, 24]} />
        <meshStandardMaterial
          color="#7d7f84"
          metalness={0.8}
          roughness={0.35}
        />
      </mesh>
    </group>
  );
}

/** The display: the poster until the video plays, then the video itself as a texture. */
function Screen({
  video,
  live,
}: {
  video: HTMLVideoElement | null;
  live: boolean;
}) {
  const poster = useTexture("/demo-poster.jpg");
  poster.colorSpace = THREE.SRGBColorSpace;
  // Made and disposed in one effect: a memoised texture would be disposed by StrictMode's
  // effect replay and then never update again.
  const [texture, setTexture] = useState<THREE.VideoTexture | null>(null);
  useEffect(() => {
    if (!video) return;
    const tex = new THREE.VideoTexture(video);
    tex.colorSpace = THREE.SRGBColorSpace;
    setTexture(tex);
    return () => tex.dispose();
  }, [video]);

  // frameloop="demand": ask for a render for every new video frame (also after a seek while paused).
  const invalidate = useThree((s) => s.invalidate);
  useEffect(() => {
    if (!video || !live) return;
    let id = 0;
    let stopped = false;
    const tick = () => {
      if (stopped) return;
      invalidate();
      id = video.requestVideoFrameCallback
        ? video.requestVideoFrameCallback(tick)
        : requestAnimationFrame(tick);
    };
    tick();
    return () => {
      stopped = true;
      if (video.cancelVideoFrameCallback) video.cancelVideoFrameCallback(id);
      else cancelAnimationFrame(id);
    };
  }, [video, live, invalidate]);

  return (
    <mesh position={[0, DISPLAY_Y, 0.003]}>
      <planeGeometry args={[DW, DH]} />
      <meshBasicMaterial
        map={live && texture ? texture : poster}
        toneMapped={false}
      />
    </mesh>
  );
}

function Lid({ lidRef, video, live }: LidProps) {
  const logo = useTexture("/logo-mark.png");
  logo.colorSpace = THREE.SRGBColorSpace;
  return (
    // Pivot on the hinge. Rotation 0 is upright; +PI/2 lies closed on the deck, screen down.
    <group ref={lidRef} position={[0, T + 0.004, -D / 2 + 0.06]}>
      {/* The lid sits just behind the hinge line, so local z in [-LT, 0]; the screen faces +z. */}
      <mesh
        geometry={GEO.lid}
        material={ALUMINIUM}
        position={[0, H / 2, -LT / 2]}
      />
      <mesh geometry={GEO.bezel} position={[0, H / 2, 0.001]}>
        {/* Matte enough that the bright studio doesn't turn the black glass grey. */}
        <meshStandardMaterial
          color="#020203"
          roughness={0.6}
          envMapIntensity={0.2}
        />
      </mesh>
      <mesh position={[0, H - 0.042, 0.002]}>
        <circleGeometry args={[0.012, 16]} />
        <meshStandardMaterial color="#1d2230" roughness={0.2} />
      </mesh>
      <Screen video={video} live={live} />
      <mesh position={[0, H / 2, -LT - 0.002]} rotation-y={Math.PI}>
        <planeGeometry args={[0.3, 0.3]} />
        <meshStandardMaterial
          map={logo}
          transparent
          roughness={0.3}
          metalness={0.4}
        />
      </mesh>
    </group>
  );
}

interface LidProps {
  lidRef: React.RefObject<THREE.Group | null>;
  video: HTMLVideoElement | null;
  live: boolean;
}

interface Props {
  progress: MotionValue<number>;
  /** The <video> to show on the screen (kept in the page, hidden). */
  video: HTMLVideoElement | null;
  /** True once the video has started playing: until then the screen shows the poster. */
  live: boolean;
  /** 2D controls laid over the screen once the lid is open. */
  overlay: React.ReactNode;
}

const clamp01 = (v: number) => Math.min(1, Math.max(0, v));
const lerp = (a: number, b: number, t: number) => a + (b - a) * t;
const CORNERS = [
  [-DW / 2, DISPLAY_Y + DH / 2],
  [DW / 2, DISPLAY_Y + DH / 2],
  [-DW / 2, DISPLAY_Y - DH / 2],
  [DW / 2, DISPLAY_Y - DH / 2],
] as const;

function Rig({
  progress,
  video,
  live,
  overlayRef,
}: Omit<Props, "overlay"> & {
  overlayRef: React.RefObject<HTMLDivElement | null>;
}) {
  const tilt = useRef<THREE.Group>(null);
  const lid = useRef<THREE.Group>(null);
  const invalidate = useThree((s) => s.invalidate);
  const v = useMemo(() => new THREE.Vector3(), []);

  // Render only when scroll moves (frameloop="demand").
  useEffect(
    () => progress.on("change", () => invalidate()),
    [progress, invalidate],
  );

  useFrame(({ camera, size }) => {
    if (!tilt.current || !lid.current) return;
    const p = progress.get();
    const t = clamp01(p / 0.62);
    const open = clamp01((p - 0.08) / 0.54);
    tilt.current.rotation.x = lerp(0.95, 0.3, t); // positive: top tipped toward the reader
    tilt.current.scale.setScalar(lerp(0.82, 1, t));
    tilt.current.position.y = lerp(0.25, 0, t);
    lid.current.rotation.x = lerp(Math.PI / 2 - 0.004, -0.22, open);

    // Lay the 2D controls over the screen's projected box; show them only once the lid is open.
    const el = overlayRef.current;
    if (!el) return;
    lid.current.updateWorldMatrix(true, false);
    let x0 = Infinity,
      y0 = Infinity,
      x1 = -Infinity,
      y1 = -Infinity;
    for (const [x, y] of CORNERS) {
      v.set(x, y, 0.004).applyMatrix4(lid.current.matrixWorld).project(camera);
      const px = ((v.x + 1) / 2) * size.width;
      const py = ((1 - v.y) / 2) * size.height;
      x0 = Math.min(x0, px);
      x1 = Math.max(x1, px);
      y0 = Math.min(y0, py);
      y1 = Math.max(y1, py);
    }
    Object.assign(el.style, {
      left: `${x0}px`,
      top: `${y0}px`,
      width: `${x1 - x0}px`,
      height: `${y1 - y0}px`,
      visibility: open > 0.94 ? "visible" : "hidden",
    });
  });

  return (
    <group ref={tilt}>
      {/* Centre the open laptop on the origin, so tilting turns it in place. */}
      <group position={[0, -0.84, 0.1]}>
        <Base />
        <Lid lidRef={lid} video={video} live={live} />
        <ContactShadows
          position={[0, -0.003, 0]}
          scale={[W * 1.7, D * 1.7]}
          opacity={0.45}
          blur={2.6}
          far={1.2}
          resolution={512}
        />
      </group>
    </group>
  );
}

export default function Laptop3D({ progress, video, live, overlay }: Props) {
  const overlayRef = useRef<HTMLDivElement>(null);
  return (
    <div className="relative h-full w-full">
      <Canvas
        frameloop="demand"
        dpr={[1, 2]}
        // Far away with a narrow lens, like product photography: a close camera makes the near
        // edge of the base look much wider than the screen.
        camera={{ position: [0, 0, 15.4], fov: 12 }}
        gl={{ antialias: true, alpha: true }}
      >
        <ambientLight intensity={0.35} />
        <directionalLight position={[2, 5, 5]} intensity={1.3} />
        {/* A local studio (no HDR download): soft boxes the aluminium can reflect. */}
        <Environment resolution={256} frames={1}>
          {/* A light room, not black: at grazing angles the metal reflects this, not darkness. */}
          <color attach="background" args={["#c9cacd"]} />
          <Lightformer
            form="rect"
            intensity={2.5}
            position={[0, 5, 1]}
            rotation-x={Math.PI / 2}
            scale={[10, 5, 1]}
          />
          <Lightformer
            form="rect"
            intensity={1.6}
            position={[-5, 1.5, 2]}
            rotation-y={Math.PI / 2}
            scale={[6, 2, 1]}
          />
          <Lightformer
            form="rect"
            intensity={1.6}
            position={[5, 1.5, 2]}
            rotation-y={-Math.PI / 2}
            scale={[6, 2, 1]}
          />
          <Lightformer
            form="rect"
            intensity={1}
            position={[0, 1, 7]}
            scale={[10, 3, 1]}
          />
        </Environment>
        <Rig
          progress={progress}
          video={video}
          live={live}
          overlayRef={overlayRef}
        />
      </Canvas>
      <div
        ref={overlayRef}
        className="absolute"
        style={{ visibility: "hidden" }}
      >
        {overlay}
      </div>
    </div>
  );
}
