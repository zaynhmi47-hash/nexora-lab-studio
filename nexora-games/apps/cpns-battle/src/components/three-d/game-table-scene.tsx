import { useEffect, useRef, type ReactNode } from "react";
import { Canvas, useFrame } from "@react-three/fiber/native";
import type { Group } from "three";
import { StyleSheet, View } from "react-native";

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
}: {
  target: [number, number, number];
  origin: [number, number, number];
  children: ReactNode;
}) {
  const ref = useRef<Group | null>(null);
  const elapsed = useRef(0);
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
  }, [target[0], target[1], target[2], origin[0], origin[1], origin[2]]);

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
                  <mesh onPointerDown={(event) => { event.stopPropagation(); onSelect?.(piece.id); }}>
                    <boxGeometry args={[0.43, 0.045, 0.68]} />
                    <meshStandardMaterial color={selected ? "#55D6E8" : "#F2EEE5"} roughness={0.72} />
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
                  <mesh onPointerDown={(event) => { event.stopPropagation(); onSelect?.(piece.id); }}>
                    <boxGeometry args={[0.43, 0.12, 0.25]} />
                    <meshStandardMaterial color={selected ? "#55D6E8" : "#F2EBDD"} roughness={0.62} />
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

function TablePieces({ mode, pieces }: { mode: GameTablePropsMode; pieces: GamePiece[] }) {
  const visible = mode === "domino" ? pieces.slice(-9) : pieces.slice(0, 3);
  const spacing = mode === "domino" ? 0.47 : 0.18;
  return (
    <group>
      {visible.map((piece, index) => {
        const center = (visible.length - 1) / 2;
        const offset = index - center;
        const target: [number, number, number] = [offset * spacing, 0.055 + (mode === "cards" ? index * 0.006 : 0), -0.78];
        return (
          <MotionPiece key={piece.id} target={target} origin={[offset * spacing * 0.25, 0.7, 0.05]}>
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

export function GameTableScene({
  mode,
  height = 210,
  pieces,
  tablePieces = [],
  selectedId = null,
  animationKey = 0,
  onSelect,
}: GameTableSceneProps) {
  return (
    <View style={[styles.frame, { height }]}>
      <Canvas
        camera={{ position: [0, 4.2, 6.3], fov: 38, near: 0.1, far: 40 }}
        dpr={1}
        gl={{ antialias: false, alpha: true, powerPreference: "low-power" }}
        frameloop="always"
        shadows={false}
      >
        <color attach="background" args={["#0B1B27"]} />
        <ambientLight intensity={1.05} />
        <directionalLight position={[3, 6, 4]} intensity={1.25} />
        <pointLight position={[-3, 2, -2]} intensity={0.45} color="#55D6E8" />
        <Table />
        <TablePieces mode={mode} pieces={tablePieces} />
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
  frame: {
    width: "100%",
    overflow: "hidden",
    borderRadius: 18,
    backgroundColor: "#0B1B27",
    borderWidth: 1,
    borderColor: "#285064",
  },
});
