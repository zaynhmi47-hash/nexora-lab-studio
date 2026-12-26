import { useEffect, useRef, useState, type ReactNode } from "react";
import { Canvas, useFrame } from "@react-three/fiber/native";
import type { Group } from "three";
import { AppState, StyleSheet, Text, View } from "react-native";

type GamePiece = {
  id: string;
  values?: [number, number];
  accent?: string;
};

type GameTableSceneProps = {
  mode: "cards" | "domino";
  height?: number;
  pieces: GamePiece[];
  tablePieces?: GamePiece[];
  opponentCount?: number;
  activeSeat?: "player" | "opponent";
  motionAction?: "deal" | "draw" | "player-play" | "opponent-play" | "discard" | "turn";
  selectedId?: string | null;
  animationKey?: number;
  onSelect?: (id: string) => void;
};

function PipRow({ value, z = 0 }: { value: number; z?: number }) {
  const patterns: Record<number, [number, number][]> = {
    0: [],
    1: [[0, 0]],
    2: [[-0.055, -0.055], [0.055, 0.055]],
    3: [[-0.055, -0.055], [0, 0], [0.055, 0.055]],
    4: [[-0.055, -0.055], [-0.055, 0.055], [0.055, -0.055], [0.055, 0.055]],
    5: [[-0.055, -0.055], [-0.055, 0.055], [0, 0], [0.055, -0.055], [0.055, 0.055]],
    6: [[-0.055, -0.06], [-0.055, 0], [-0.055, 0.06], [0.055, -0.06], [0.055, 0], [0.055, 0.06]],
  };
  return (
    <group>
      {(patterns[Math.max(0, Math.min(6, value))] ?? []).map(([x, y], index) => (
        <mesh key={index} position={[x, 0.068, z + y]}>
          <sphereGeometry args={[0.018, 6, 6]} />
          <meshStandardMaterial color="#172333" />
        </mesh>
      ))}
    </group>
  );
}

function MotionPiece({
  target,
  origin,
  children,
  animationKey = 0,
}: {
  target: [number, number, number];
  origin: [number, number, number];
  children: ReactNode;
  animationKey?: number;
}) {
  const ref = useRef<Group | null>(null);
  const elapsed = useRef(0);\n  const intervalFrames = useRef(0);
  const settled = useRef(false);
  const initialized = useRef(false);
  const start = useRef<[number, number, number]>(origin);

  useEffect(() => {
    if (!ref.current) return;
    if (!initialized.current) {
      ref.current.position.set(...origin);
      initialized.current = true;
    }
    start.current = [ref.current.position.x, ref.current.position.y, ref.current.position.z];
    elapsed.current = 0;
    settled.current = false;
  }, [target[0], target[1], target[2], origin[0], origin[1], origin[2], animationKey]);

  useFrame((_, delta) => {
    if (!ref.current || settled.current) return;
    elapsed.current = Math.min(1, elapsed.current + delta / 0.42);
    const t = elapsed.current;
    const eased = 1 - Math.pow(1 - t, 3);
    ref.current.position.set(
      start.current[0] + (target[0] - start.current[0]) * eased,
      start.current[1] + (target[1] - start.current[1]) * eased + Math.sin(t * Math.PI) * 0.22,
      start.current[2] + (target[2] - start.current[2]) * eased,
    );
    ref.current.rotation.x = Math.sin(t * Math.PI) * 0.08;
    if (t >= 1) {
      settled.current = true;
      ref.current.position.set(...target);
      ref.current.rotation.x = 0;
    }
  });

  return <group ref={ref}>{children}</group>;
}

function FloatingProps({
  mode,
  pieces,
  selectedId,
  animationKey,
  onSelect,
}: {
  mode: GameTablePropsMode;
  pieces: GamePiece[];
  selectedId: string | null;
  animationKey: number;
  onSelect?: (id: string) => void;
}) {
  // animationKey is retained as an event sequence for future action-specific choreography.
  void animationKey;
  const visiblePieces = pieces.slice(0, 12);
  const spacing = Math.min(0.49, 4.3 / Math.max(1, visiblePieces.length - 1));

  return (
    <group position={[0, 0.16, 0.62]}>
      {visiblePieces.map((piece, index) => {
        const selected = selectedId === piece.id;
        const center = (visiblePieces.length - 1) / 2;
        const offset = index - center;
        const position: [number, number, number] = [
          offset * spacing,
          (mode === "cards" ? 0.12 : 0.13) + Math.abs(offset) * 0.018,
          mode === "cards" ? Math.abs(offset) * 0.045 : 0,
        ];
        return (
          <MotionPiece
            key={piece.id}
            target={position}
            origin={[position[0] * 0.35, position[1] + 0.72, position[2] + 0.75]}
          >
            <group position={[0, selected ? 0.2 : 0, 0]} rotation={mode === "cards" ? [0.04, 0, offset * -0.055] : [0, 0, offset * -0.012]}>
              {mode === "cards" ? (
                <>
                  {selected && <mesh position={[0, -0.018, 0]}><boxGeometry args={[0.47, 0.012, 0.72]} /><meshStandardMaterial color="#55D6E8" emissive="#16899B" emissiveIntensity={0.7} /></mesh>}
                  <mesh onPointerDown={(event) => { event.stopPropagation(); onSelect?.(piece.id); }}>
                    <boxGeometry args={[0.43, 0.045, 0.68]} />
                    <meshStandardMaterial color={selected ? "#D9FAFF" : "#F2EEE5"} emissive={selected ? "#16899B" : "#000000"} emissiveIntensity={selected ? 0.35 : 0} roughness={0.72} />
                  </mesh>
                  <mesh position={[0, 0.025, 0]}>
                    <boxGeometry args={[0.36, 0.008, 0.61]} />
                    <meshStandardMaterial color={piece.accent ?? "#183C55"} roughness={0.8} />
                  </mesh>
                  <mesh position={[0, 0.032, 0]}>
                    <boxGeometry args={[0.1, 0.008, 0.1]} />
                    <meshStandardMaterial color="#F5F0E6" roughness={0.8} />
                  </mesh>
                </>
              ) : (
                <>
                  {selected && <mesh position={[0, -0.066, 0]}><boxGeometry args={[0.47, 0.012, 0.29]} /><meshStandardMaterial color="#55D6E8" emissive="#16899B" emissiveIntensity={0.7} /></mesh>}
                  <mesh onPointerDown={(event) => { event.stopPropagation(); onSelect?.(piece.id); }}>
                    <boxGeometry args={[0.43, 0.12, 0.25]} />
                    <meshStandardMaterial color={selected ? "#D9FAFF" : "#F2EBDD"} emissive={selected ? "#16899B" : "#000000"} emissiveIntensity={selected ? 0.35 : 0} roughness={0.62} />
                  </mesh>
                  <mesh position={[0, 0.066, 0]}>
                    <boxGeometry args={[0.014, 0.012, 0.22]} />
                    <meshStandardMaterial color="#7A8791" />
                  </mesh>
                  <PipRow value={piece.values?.[0] ?? 0} z={-0.065} />
                  <PipRow value={piece.values?.[1] ?? 0} z={0.065} />
                </>
              )}
            </group>
          </MotionPiece>
        );
      })}
    </group>
  );
}

function TablePieces({ mode, pieces, action, animationKey }: { mode: GameTablePropsMode; pieces: GamePiece[]; action: string; animationKey: number }) {
  const visible = mode === "domino" ? pieces.slice(-9) : pieces.slice(0, 3);
  const spacing = mode === "domino" ? 0.47 : 0.18;
  return (
    <group>
      {visible.map((piece, index) => {
        const center = (visible.length - 1) / 2;
        const offset = index - center;
        const target: [number, number, number] = [offset * spacing, 0.055 + (mode === "cards" ? index * 0.006 : 0), -0.78];
        return (
          <MotionPiece key={piece.id} target={target} origin={action === "opponent-play" ? [offset * spacing * 0.2, 0.62, -1.28] : [offset * spacing * 0.2, 0.62, 0.68]} animationKey={animationKey}>
            <group rotation={mode === "cards" ? [-0.03, 0, offset * -0.025] : [0, 0, 0]}>
              {mode === "domino" ? (
                <>
                  <mesh>
                    <boxGeometry args={[0.42, 0.12, 0.24]} />
                    <meshStandardMaterial color="#F2EBDD" roughness={0.65} />
                  </mesh>
                  <mesh position={[0, 0.066, 0]}>
                    <boxGeometry args={[0.014, 0.012, 0.21]} />
                    <meshStandardMaterial color="#7A8791" />
                  </mesh>
                  <PipRow value={piece.values?.[0] ?? 0} z={-0.062} />
                  <PipRow value={piece.values?.[1] ?? 0} z={0.062} />
                </>
              ) : (
                <>
                  <mesh>
                    <boxGeometry args={[0.43, 0.045, 0.68]} />
                    <meshStandardMaterial color="#F2EEE5" roughness={0.72} />
                  </mesh>
                  <mesh position={[0, 0.025, 0]}>
                    <boxGeometry args={[0.36, 0.008, 0.61]} />
                    <meshStandardMaterial color={piece.accent ?? "#183C55"} roughness={0.8} />
                  </mesh>
                  <mesh position={[0, 0.032, 0]}>
                    <boxGeometry args={[0.1, 0.008, 0.1]} />
                    <meshStandardMaterial color="#F5F0E6" roughness={0.8} />
                  </mesh>
                </>
              )}
            </group>
          </MotionPiece>
        );
      })}
    </group>
  );
}

type GameTablePropsMode = "cards" | "domino";

function SeatIndicator({ active, position }: { active: boolean; position: [number, number, number] }) {
  const ref = useRef<Group | null>(null);
  useFrame((_, delta) => {
    if (!ref.current) return;
    const pulse = 1 + Math.sin(Date.now() * 0.004) * (active ? 0.055 : 0.012);
    ref.current.scale.setScalar(pulse);
    ref.current.rotation.y += delta * (active ? 0.35 : 0.08);
  });
  return (
    <group ref={ref} position={position} rotation={[-Math.PI / 2, 0, 0]}>
      <mesh>
        <torusGeometry args={[0.24, active ? 0.035 : 0.018, 5, 20]} />
        <meshStandardMaterial color={active ? "#55D6E8" : "#587181"} emissive={active ? "#1B91A5" : "#142B38"} emissiveIntensity={active ? 0.8 : 0.15} />
      </mesh>
      <mesh>
        <circleGeometry args={[0.17, 16]} />
        <meshStandardMaterial color={active ? "#164D58" : "#1A303B"} transparent opacity={0.8} />
      </mesh>
    </group>
  );
}

function OpponentPieces({ mode, count }: { mode: GameTablePropsMode; count: number }) {
  const visibleCount = Math.min(Math.max(0, count), 10);
  const spacing = Math.min(0.38, 3.3 / Math.max(1, visibleCount - 1));
  return (
    <group position={[0, 0.015, -1.22]}>
      {Array.from({ length: visibleCount }, (_, index) => {
        const offset = index - (visibleCount - 1) / 2;
        return (
          <group key={index} position={[offset * spacing, 0.035 + index * 0.002, 0]} rotation={mode === "cards" ? [-0.02, 0, offset * -0.035] : [0, 0, offset * -0.012]}>
            {mode === "cards" ? (
              <>
                <mesh>
                  <boxGeometry args={[0.32, 0.035, 0.48]} />
                  <meshStandardMaterial color="#183C55" roughness={0.82} />
                </mesh>
                <mesh position={[0, 0.021, 0]}>
                  <boxGeometry args={[0.27, 0.006, 0.42]} />
                  <meshStandardMaterial color="#55D6E8" roughness={0.75} />
                </mesh>
                <mesh position={[0, 0.026, 0]}>
                  <boxGeometry args={[0.08, 0.006, 0.08]} />
                  <meshStandardMaterial color="#F2EEE5" />
                </mesh>
              </>
            ) : (
              <>
                <mesh>
                  <boxGeometry args={[0.34, 0.09, 0.19]} />
                  <meshStandardMaterial color="#183C55" roughness={0.82} />
                </mesh>
                <mesh position={[0, 0.048, 0]}>
                  <boxGeometry args={[0.27, 0.008, 0.13]} />
                  <meshStandardMaterial color="#55D6E8" roughness={0.75} />
                </mesh>
              </>
            )}
          </group>
        );
      })}
    </group>
  );
}

function Table() {
  return (
    <group>
      <mesh position={[0, -0.18, 0]}>
        <boxGeometry args={[5.2, 0.32, 3.5]} />
        <meshStandardMaterial color="#123B35" roughness={0.92} />
      </mesh>
      <mesh position={[0, -0.38, 0]}>
        <boxGeometry args={[5.05, 0.12, 3.34]} />
        <meshStandardMaterial color="#563B2D" roughness={0.76} />
      </mesh>
      {[-2.15, 2.15].map((x) => (
        <mesh key={x} position={[x, -0.72, 0]}>
          <boxGeometry args={[0.22, 0.62, 0.22]} />
          <meshStandardMaterial color="#60432F" roughness={0.8} />
        </mesh>
      ))}
    </group>
  );
}


function FrameDiagnostics() {
  const [metrics, setMetrics] = useState({ fps: 0, p95: 0 });
  const frames = useRef<number[]>([]);
  const elapsed = useRef(0);

  useFrame((_, delta) => {
    const frameMs = Math.min(250, delta * 1000);\n    intervalFrames.current += 1;
    frames.current.push(frameMs);
    if (frames.current.length > 120) frames.current.shift();
    elapsed.current += delta;
    if (elapsed.current < 1) return;
    elapsed.current %= 1;
    const samples = [...frames.current].sort((a, b) => a - b);
    const p95 = samples.length ? samples[Math.min(samples.length - 1, Math.ceil(samples.length * 0.95) - 1)] : 0;
    setMetrics({ fps: intervalFrames.current, p95 });\n    intervalFrames.current = 0;
  });

  return (
    <View pointerEvents="none" style={styles.diagnostics}>
      <Text style={styles.diagnosticsText}>FPS ~{metrics.fps} · P95 {metrics.p95.toFixed(1)} ms</Text>
    </View>
  );
}

export function GameTableScene({
  mode,
  height = 210,
  pieces,
  tablePieces = [],
  opponentCount = 0,
  activeSeat = "player",
  motionAction = "deal",
  selectedId = null,
  animationKey = 0,
  onSelect,
}: GameTableSceneProps) {
  return (
    <View style={[styles.frame, { height }]}>
      {__DEV__ && <View pointerEvents="none" style={styles.diagnosticsHud}><FrameDiagnostics /></View>}\n      <View pointerEvents="none" style={styles.turnOverlay}><View style={[styles.turnDot, activeSeat === "opponent" && styles.opponentDot]} /><Text style={styles.turnText}>{activeSeat === "player" ? "GILIRAN ANDA" : "GILIRAN BOT"}</Text></View>
      <Canvas
        camera={{ position: [0, 4.2, 6.3], fov: 38, near: 0.1, far: 40 }}
        dpr={1}
        gl={{ antialias: false, alpha: true, powerPreference: "low-power" }}
        frameloop={appActive ? "always" : "never"}
        shadows={false}
      >
        <color attach="background" args={["#0B1B27"]} />
        <ambientLight intensity={1.05} />
        <directionalLight position={[3, 6, 4]} intensity={1.25} />
        <pointLight position={[-3, 2, -2]} intensity={0.45} color="#55D6E8" />
        <Table />
        <TablePieces mode={mode} pieces={tablePieces} action={motionAction} animationKey={animationKey} />
        <OpponentPieces mode={mode} count={opponentCount} />
        <SeatIndicator active={activeSeat === "opponent"} position={[0, 0.025, -1.62]} />
        <SeatIndicator active={activeSeat === "player"} position={[0, 0.025, 1.28]} />
        <FloatingProps
          mode={mode}
          pieces={pieces}
          selectedId={selectedId}
          animationKey={animationKey}
          onSelect={onSelect}
        />
      </Canvas>
    </View>
  );
}

const styles = StyleSheet.create({
  diagnosticsHud: { position: "absolute", zIndex: 3, top: 10, right: 8 },\n  diagnostics: { backgroundColor: "rgba(8,17,31,0.82)", borderRadius: 8, paddingHorizontal: 7, paddingVertical: 5 },\n  diagnosticsText: { color: "#B7C8D8", fontSize: 8, fontWeight: "700", fontVariant: ["tabular-nums"] },\n  turnOverlay: { position: "absolute", zIndex: 2, top: 10, left: 10, flexDirection: "row", alignItems: "center", gap: 6, paddingHorizontal: 9, paddingVertical: 6, borderRadius: 20, backgroundColor: "rgba(8,17,31,0.82)", borderWidth: 1, borderColor: "#285064" },
  turnDot: { width: 7, height: 7, borderRadius: 4, backgroundColor: "#55D6E8" },
  opponentDot: { backgroundColor: "#F0B56B" },
  turnText: { color: "#E8F4FA", fontSize: 8, fontWeight: "900", letterSpacing: 0.8 },
  frame: {
    width: "100%",
    overflow: "hidden",
    borderRadius: 18,
    backgroundColor: "#0B1B27",
    borderWidth: 1,
    borderColor: "#285064",
  },
});
