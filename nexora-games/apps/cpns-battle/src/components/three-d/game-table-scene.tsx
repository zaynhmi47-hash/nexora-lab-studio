import { useEffect, useRef } from "react";
import { Canvas, useFrame } from "@react-three/fiber/native";
import type { Group } from "three";
import { StyleSheet, View } from "react-native";

type GameTableSceneProps = {
  mode: "cards" | "domino";
  height?: number;
  selectedIndex?: number | null;
  animationKey?: number;
  onSelect?: (index: number) => void;
};

function FloatingProps({
  mode,
  selectedIndex,
  animationKey,
  onSelect,
}: {
  mode: GameTableSceneProps["mode"];
  selectedIndex: number | null;
  animationKey: number;
  onSelect?: (index: number) => void;
}) {
  const group = useRef<Group | null>(null);
  const progress = useRef(1);
  const active = useRef(false);

  useEffect(() => {
    if (animationKey > 0) {
      progress.current = 0;
      active.current = true;
    }
  }, [animationKey]);

  useFrame((_, delta) => {
    if (!group.current) return;
    group.current.rotation.y += delta * 0.012;
    if (active.current) {
      progress.current = Math.min(1, progress.current + delta * 2.8);
      const wave = Math.sin(progress.current * Math.PI);
      group.current.position.y = 0.16 + wave * 0.24;
      group.current.rotation.x = wave * 0.055;
      if (progress.current >= 1) {
        active.current = false;
        group.current.position.y = 0.16;
        group.current.rotation.x = 0;
      }
    }
  });

  return (
    <group ref={group} position={[0, 0.16, 0]}>
      {Array.from({ length: 5 }, (_, i) => {
        const selected = selectedIndex === i;
        const position: [number, number, number] =
          mode === "cards"
            ? [(i - 2) * 0.48, 0.12 + (i % 2) * 0.035 + (selected ? 0.2 : 0), (i % 2) * 0.12]
            : [(i - 2) * 0.64, 0.13 + (selected ? 0.2 : 0), 0];
        return (
          <group
            key={i}
            position={position}
            rotation={mode === "cards" ? [0.04, 0, (i - 2) * -0.12] : [0, 0, i % 2 ? 0.025 : -0.025]}
          >
            {mode === "cards" ? (
              <>
                <mesh
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    onSelect?.(i);
                  }}
                >
                  <boxGeometry args={[0.72, 0.045, 1.02]} />
                  <meshStandardMaterial color={selected ? "#55D6E8" : i === 2 ? "#F8F4E9" : "#DDE7EF"} roughness={0.72} />
                </mesh>
                <mesh position={[0, 0.025, 0]}>
                  <boxGeometry args={[0.64, 0.008, 0.92]} />
                  <meshStandardMaterial color={selected ? "#0D6672" : i === 2 ? "#D94A62" : "#183C55"} roughness={0.8} />
                </mesh>
                <mesh position={[0, 0.032, 0]}>
                  <boxGeometry args={[0.16, 0.008, 0.22]} />
                  <meshStandardMaterial color="#F5F0E6" roughness={0.8} />
                </mesh>
              </>
            ) : (
              <>
                <mesh
                  onPointerDown={(event) => {
                    event.stopPropagation();
                    onSelect?.(i);
                  }}
                >
                  <boxGeometry args={[0.58, 0.12, 0.3]} />
                  <meshStandardMaterial color={selected ? "#55D6E8" : "#F2EBDD"} roughness={0.62} />
                </mesh>
                <mesh position={[0, 0.066, 0]}>
                  <boxGeometry args={[0.018, 0.012, 0.26]} />
                  <meshStandardMaterial color="#7A8791" />
                </mesh>
                <mesh position={[-0.14, 0.071, 0]}>
                  <sphereGeometry args={[0.035, 8, 8]} />
                  <meshStandardMaterial color="#172333" />
                </mesh>
                <mesh position={[0.14, 0.071, 0]}>
                  <sphereGeometry args={[0.035, 8, 8]} />
                  <meshStandardMaterial color="#172333" />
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

export function GameTableScene({
  mode,
  height = 210,
  selectedIndex = null,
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
        <FloatingProps
          mode={mode}
          selectedIndex={selectedIndex}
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
