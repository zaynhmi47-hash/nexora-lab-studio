import { useRef } from "react";
import { Canvas, useFrame } from "@react-three/fiber/native";
import type { Group } from "three";
import { StyleSheet, View } from "react-native";

type GameTableSceneProps = { mode: "cards" | "domino"; height?: number };

function FloatingProps({ mode }: { mode: GameTableSceneProps["mode"] }) {
  const group = useRef<Group | null>(null);
  useFrame((_, delta) => {
    if (group.current) group.current.rotation.y += delta * 0.045;
  });

  return (
    <group ref={group} position={[0, 0.16, 0]}>
      {mode === "cards" ? (
        <>
          {Array.from({ length: 5 }, (_, i) => (
            <group key={i} position={[(i - 2) * 0.48, 0.12 + (i % 2) * 0.035, (i % 2) * 0.12]} rotation={[0.04, 0, (i - 2) * -0.12]}>
              <mesh castShadow receiveShadow>
                <boxGeometry args={[0.72, 0.045, 1.02]} />
                <meshStandardMaterial color={i === 2 ? "#F8F4E9" : "#DDE7EF"} roughness={0.72} />
              </mesh>
              <mesh position={[0, 0.025, 0]}>
                <boxGeometry args={[0.64, 0.008, 0.92]} />
                <meshStandardMaterial color={i === 2 ? "#D94A62" : "#183C55"} roughness={0.8} />
              </mesh>
              <mesh position={[0, 0.032, 0]}>
                <boxGeometry args={[0.16, 0.008, 0.22]} />
                <meshStandardMaterial color="#F5F0E6" roughness={0.8} />
              </mesh>
            </group>
          ))}
        </>
      ) : (
        <>
          {Array.from({ length: 5 }, (_, i) => (
            <group key={i} position={[(i - 2) * 0.64, 0.13, 0]} rotation={[0, 0, i % 2 ? 0.025 : -0.025]}>
              <mesh castShadow receiveShadow>
                <boxGeometry args={[0.58, 0.12, 0.3]} />
                <meshStandardMaterial color="#F2EBDD" roughness={0.62} />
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
            </group>
          ))}
        </>
      )}
    </group>
  );
}

function Table() {
  return (
    <group>
      <mesh position={[0, -0.18, 0]} receiveShadow>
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

export function GameTableScene({ mode, height = 210 }: GameTableSceneProps) {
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
        <FloatingProps mode={mode} />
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
