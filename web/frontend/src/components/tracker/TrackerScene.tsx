import { useMemo } from "react";
import { Canvas } from "@react-three/fiber";
import { Html, Line, OrbitControls } from "@react-three/drei";
import * as THREE from "three";

interface Orientation {
  angle_deg: number;
  surface_tilt_deg: number;
  surface_azimuth_deg: number;
}

export interface TrackerSceneProps {
  currentDeg: number;
  recommendedDeg: number;
  solarZenithDeg: number;
  solarAzimuthDeg: number;
  orientations: Orientation[];
  reducedMotion: boolean;
}

function degToRad(deg: number): number {
  return (deg * Math.PI) / 180;
}

/**
 * ENU (East=+X, Up=+Y, North=-Z) right-handed mapping from pvlib zenith/azimuth.
 * Azimuth is measured clockwise from North (0=N, 90=E, 180=S, 270=W).
 */
function enuVector(zenithOrTiltDeg: number, azimuthDeg: number): THREE.Vector3 {
  const z = degToRad(zenithOrTiltDeg);
  const a = degToRad(azimuthDeg);
  const east = Math.sin(z) * Math.sin(a);
  const north = Math.sin(z) * Math.cos(a);
  const up = Math.cos(z);
  return new THREE.Vector3(east, up, -north).normalize();
}

function normalToQuaternion(normal: THREE.Vector3): THREE.Quaternion {
  const q = new THREE.Quaternion();
  q.setFromUnitVectors(new THREE.Vector3(0, 1, 0), normal.clone().normalize());
  return q;
}

function findOrientation(orientations: Orientation[], targetDeg: number): Orientation {
  let best = orientations[0] ?? { angle_deg: targetDeg, surface_tilt_deg: Math.abs(targetDeg), surface_azimuth_deg: targetDeg >= 0 ? 270 : 90 };
  let bestDiff = Math.abs(best.angle_deg - targetDeg);
  for (const o of orientations) {
    const diff = Math.abs(o.angle_deg - targetDeg);
    if (diff < bestDiff) {
      best = o;
      bestDiff = diff;
    }
  }
  return best;
}

export default function TrackerScene({
  currentDeg,
  recommendedDeg,
  solarZenithDeg,
  solarAzimuthDeg,
  orientations,
  reducedMotion,
}: TrackerSceneProps) {
  const sunDir = useMemo(() => enuVector(solarZenithDeg, solarAzimuthDeg), [solarZenithDeg, solarAzimuthDeg]);
  const sunUp = solarZenithDeg < 90;
  const sunPos = useMemo(() => sunDir.clone().multiplyScalar(5.5), [sunDir]);

  const currentOrient = useMemo(() => findOrientation(orientations, currentDeg), [orientations, currentDeg]);
  const recOrient = useMemo(() => findOrientation(orientations, recommendedDeg), [orientations, recommendedDeg]);

  const currentNormal = useMemo(
    () => enuVector(currentOrient.surface_tilt_deg, currentOrient.surface_azimuth_deg),
    [currentOrient],
  );
  const recNormal = useMemo(
    () => enuVector(recOrient.surface_tilt_deg, recOrient.surface_azimuth_deg),
    [recOrient],
  );

  const currentQuat = useMemo(() => normalToQuaternion(currentNormal), [currentNormal]);
  const recQuat = useMemo(() => normalToQuaternion(recNormal), [recNormal]);
  const isMoving = Math.abs(recommendedDeg - currentDeg) > 0.01;

  return (
    <Canvas camera={{ position: [4.2, 3.6, 5.2], fov: 42 }} dpr={[1, 2]}>
      <color attach="background" args={["#0f172a"]} />
      <ambientLight intensity={sunUp ? 0.55 : 0.25} />
      <directionalLight
        position={[sunPos.x, Math.max(sunPos.y, 0.5), sunPos.z]}
        intensity={sunUp ? 1.8 : 0.2}
        color={sunUp ? "#fde68a" : "#64748b"}
      />

      {/* Ground horizon disk */}
      <mesh rotation={[-Math.PI / 2, 0, 0]} position={[0, -1.2, 0]}>
        <circleGeometry args={[5.5, 48]} />
        <meshStandardMaterial color="#1e293b" roughness={0.95} metalness={0.05} />
      </mesh>
      <gridHelper args={[10, 10, "#334155", "#1e293b"]} position={[0, -1.19, 0]} />

      {/* Compass markers */}
      <Html position={[0, -1.05, -4.6]} center>
        <span className="rounded bg-slate-900/80 px-1.5 py-0.5 text-[10px] font-bold text-slate-200">N (0°)</span>
      </Html>
      <Html position={[4.6, -1.05, 0]} center>
        <span className="rounded bg-slate-900/80 px-1.5 py-0.5 text-[10px] font-bold text-amber-300">E (90° / −)</span>
      </Html>
      <Html position={[0, -1.05, 4.6]} center>
        <span className="rounded bg-slate-900/80 px-1.5 py-0.5 text-[10px] font-bold text-slate-200">S (180°)</span>
      </Html>
      <Html position={[-4.6, -1.05, 0]} center>
        <span className="rounded bg-slate-900/80 px-1.5 py-0.5 text-[10px] font-bold text-sky-300">W (270° / +)</span>
      </Html>

      {/* Pedestal and horizontal N-S torque tube axis (axis_azimuth=180, axis_tilt=0) */}
      <mesh position={[0, -0.6, 0]}>
        <cylinderGeometry args={[0.12, 0.2, 1.2, 16]} />
        <meshStandardMaterial color="#64748b" metalness={0.7} roughness={0.35} />
      </mesh>
      <mesh rotation={[Math.PI / 2, 0, 0]} position={[0, 0, 0]}>
        <cylinderGeometry args={[0.06, 0.06, 3.2, 16]} />
        <meshStandardMaterial color="#94a3b8" metalness={0.8} roughness={0.25} />
      </mesh>

      {/* Current panel ghost when moving */}
      {isMoving && (
        <group quaternion={currentQuat}>
          <mesh position={[0, 0.08, 0]}>
            <boxGeometry args={[2.2, 0.06, 1.35]} />
            <meshStandardMaterial color="#38bdf8" transparent opacity={0.32} wireframe={false} />
          </mesh>
        </group>
      )}

      {/* Recommended / Active PV panel */}
      <group quaternion={recQuat}>
        <mesh position={[0, 0.08, 0]}>
          <boxGeometry args={[2.2, 0.08, 1.35]} />
          <meshStandardMaterial color="#0c4a6e" metalness={0.45} roughness={0.25} />
        </mesh>
        {/* Top frame border */}
        <mesh position={[0, 0.125, 0]}>
          <boxGeometry args={[2.24, 0.015, 1.39]} />
          <meshStandardMaterial color="#d97706" metalness={0.5} roughness={0.35} />
        </mesh>
        {/* Panel normal vector arrow */}
        <Line
          points={[
            [0, 0.14, 0],
            [0, 1.25, 0],
          ]}
          color="#f59e0b"
          lineWidth={2.5}
        />
      </group>

      {/* Sun sphere & ray */}
      {sunUp ? (
        <>
          <mesh position={[sunPos.x, sunPos.y, sunPos.z]}>
            <sphereGeometry args={[0.28, 24, 24]} />
            <meshBasicMaterial color="#fbbf24" />
          </mesh>
          <Line
            points={[
              [0, 0.12, 0],
              [sunPos.x, sunPos.y, sunPos.z],
            ]}
            color="#fde047"
            lineWidth={1.5}
            dashed
            dashSize={0.2}
            gapSize={0.14}
          />
          <Html position={[sunPos.x, sunPos.y + 0.55, sunPos.z]} center>
            <span className="rounded bg-amber-500/90 px-1.5 py-0.5 text-[10px] font-semibold text-slate-950 whitespace-nowrap">
              Sun z={solarZenithDeg.toFixed(1)}° a={solarAzimuthDeg.toFixed(1)}°
            </span>
          </Html>
        </>
      ) : (
        <Html position={[0, 1.9, 0]} center>
          <span className="rounded bg-slate-800/95 px-2 py-1 text-xs font-medium text-slate-200 border border-slate-600">
            Sun below horizon (z={solarZenithDeg.toFixed(1)}°)
          </span>
        </Html>
      )}

      <OrbitControls enableDamping={!reducedMotion} minDistance={3.2} maxDistance={11} maxPolarAngle={Math.PI / 2 - 0.05} />
    </Canvas>
  );
}
