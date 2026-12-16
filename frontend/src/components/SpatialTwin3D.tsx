"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import * as THREE from "three";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import type {
  ContagionReport,
  GraphNodeState,
  SpatialBioGraph,
  StressKind,
} from "@/lib/types";

const STRESS_COLORS: Record<StressKind, string> = {
  healthy: "#10b981",
  drought: "#f59e0b",
  pathogen: "#f43f5e",
  toxin: "#a855f7",
  thermal: "#fb923c",
};

interface SpatialTwin3DProps {
  graph: SpatialBioGraph | null;
  contagion: ContagionReport | null;
  selectedNodeId: string | null;
  onSelectNode: (nodeId: string) => void;
  focusStressedOnly: boolean;
  showSatelliteBbox: boolean;
}

interface ProjectedPos {
  x: number;
  y: number;
  z: number;
}

function projectNodes(nodes: Record<string, GraphNodeState>): Record<string, ProjectedPos> {
  const list = Object.values(nodes);
  if (list.length === 0) return {};

  const lats = list.map((n) => n.latitude);
  const lons = list.map((n) => n.longitude);
  const elevs = list.map((n) => n.elevation_m);

  const midLat = (Math.min(...lats) + Math.max(...lats)) / 2;
  const midLon = (Math.min(...lons) + Math.max(...lons)) / 2;
  const minElev = Math.min(...elevs);
  const spanLat = Math.max(0.002, Math.max(...lats) - Math.min(...lats));
  const spanLon = Math.max(0.002, Math.max(...lons) - Math.min(...lons));
  const span = Math.max(spanLat, spanLon);
  const scale = 14 / span;

  const out: Record<string, ProjectedPos> = {};
  for (const n of list) {
    out[n.node_id] = {
      x: (n.longitude - midLon) * scale,
      y: 0.9 + (n.elevation_m - minElev) * 0.12,
      z: -(n.latitude - midLat) * scale,
    };
  }
  return out;
}

export function SpatialTwin3D({
  graph,
  contagion,
  selectedNodeId,
  onSelectNode,
  focusStressedOnly,
  showSatelliteBbox,
}: SpatialTwin3DProps) {
  const mountRef = useRef<HTMLDivElement | null>(null);
  const [webglFailed, setWebglFailed] = useState(false);
  const [hoveredNode, setHoveredNode] = useState<GraphNodeState | null>(null);

  const graphRef = useRef(graph);
  const contagionRef = useRef(contagion);
  const selectedRef = useRef(selectedNodeId);
  const focusStressedRef = useRef(focusStressedOnly);
  const showBboxRef = useRef(showSatelliteBbox);
  const onSelectRef = useRef(onSelectNode);

  graphRef.current = graph;
  contagionRef.current = contagion;
  selectedRef.current = selectedNodeId;
  focusStressedRef.current = focusStressedOnly;
  showBboxRef.current = showSatelliteBbox;
  onSelectRef.current = onSelectNode;

  const projected = useMemo(
    () => (graph ? projectNodes(graph.nodes) : {}),
    [graph]
  );

  // Three.js scene lifecycle
  useEffect(() => {
    const container = mountRef.current;
    if (!container || webglFailed) return;

    let renderer: THREE.WebGLRenderer;
    try {
      renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true });
    } catch {
      setWebglFailed(true);
      return;
    }

    const width = container.clientWidth || 800;
    const height = container.clientHeight || 480;
    renderer.setSize(width, height);
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    container.innerHTML = "";
    container.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.fog = new THREE.FogExp2("#070d14", 0.022);

    const camera = new THREE.PerspectiveCamera(48, width / height, 0.1, 200);
    camera.position.set(13, 12, 16);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;
    controls.dampingFactor = 0.07;
    controls.maxPolarAngle = Math.PI / 2 - 0.05;

    // Lighting
    scene.add(new THREE.AmbientLight("#94a3b8", 1.1));
    const dirLight = new THREE.DirectionalLight("#e2e8f0", 1.4);
    dirLight.position.set(12, 22, 10);
    scene.add(dirLight);

    // Terrain grid
    const grid = new THREE.GridHelper(28, 28, "#1e3a5f", "#0f2035");
    scene.add(grid);

    // Dynamic groups
    const bboxGroup = new THREE.Group();
    const edgeGroup = new THREE.Group();
    const nodeGroup = new THREE.Group();
    const pulseGroup = new THREE.Group();
    scene.add(bboxGroup, edgeGroup, nodeGroup, pulseGroup);

    const raycaster = new THREE.Raycaster();
    const pointer = new THREE.Vector2();
    const nodeMeshes: THREE.Mesh[] = [];

    const handlePointerMove = (e: PointerEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(nodeMeshes, false);
      if (hits.length > 0) {
        const nid = hits[0].object.userData.nodeId as string;
        const node = graphRef.current?.nodes[nid] ?? null;
        setHoveredNode(node);
        renderer.domElement.style.cursor = "pointer";
      } else {
        setHoveredNode(null);
        renderer.domElement.style.cursor = "grab";
      }
    };

    const handleClick = (e: MouseEvent) => {
      const rect = renderer.domElement.getBoundingClientRect();
      pointer.x = ((e.clientX - rect.left) / rect.width) * 2 - 1;
      pointer.y = -((e.clientY - rect.top) / rect.height) * 2 + 1;
      raycaster.setFromCamera(pointer, camera);
      const hits = raycaster.intersectObjects(nodeMeshes, false);
      if (hits.length > 0) {
        const nid = hits[0].object.userData.nodeId as string;
        onSelectRef.current(nid);
      }
    };

    renderer.domElement.addEventListener("pointermove", handlePointerMove);
    renderer.domElement.addEventListener("click", handleClick);

    const handleResize = () => {
      if (!container) return;
      const w = container.clientWidth || 800;
      const h = container.clientHeight || 480;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    };
    window.addEventListener("resize", handleResize);

    let lastSignature = "";
    const pulseMeta: Array<{
      mesh: THREE.Mesh;
      from: THREE.Vector3;
      to: THREE.Vector3;
      speed: number;
      phase: number;
    }> = [];

    let animId = 0;
    const clock = new THREE.Clock();

    const rebuildObjects = () => {
      const g = graphRef.current;
      if (!g) return;
      const posMap = projectNodes(g.nodes);
      const stressedSet = new Set(contagionRef.current?.stressed_node_ids ?? []);

      // Satellite BBox wireframe
      bboxGroup.clear();
      if (showBboxRef.current) {
        const boxGeo = new THREE.BoxGeometry(20, 0.08, 20);
        const edgesGeo = new THREE.EdgesGeometry(boxGeo);
        const line = new THREE.LineSegments(
          edgesGeo,
          new THREE.LineBasicMaterial({
            color: "#38bdf8",
            transparent: true,
            opacity: 0.35,
          })
        );
        line.position.y = 7.2;
        bboxGroup.add(line);
      }

      // Edges
      edgeGroup.clear();
      for (const edge of g.edges) {
        const p1 = posMap[edge.source];
        const p2 = posMap[edge.target];
        if (!p1 || !p2) continue;

        const isIncidentStressed =
          stressedSet.has(edge.source) || stressedSet.has(edge.target);
        const dim = focusStressedRef.current && !isIncidentStressed;

        const geom = new THREE.BufferGeometry().setFromPoints([
          new THREE.Vector3(p1.x, p1.y, p1.z),
          new THREE.Vector3(p2.x, p2.y, p2.z),
        ]);
        const mat = new THREE.LineBasicMaterial({
          color: edge.kind === "mycorrhizal" ? "#2dd4bf" : "#475569",
          transparent: true,
          opacity: dim ? 0.12 : edge.kind === "mycorrhizal" ? 0.78 : 0.32,
        });
        edgeGroup.add(new THREE.Line(geom, mat));
      }

      // Nodes
      nodeGroup.clear();
      nodeMeshes.length = 0;

      for (const node of Object.values(g.nodes)) {
        const p = posMap[node.node_id];
        if (!p) continue;
        const isSelected = node.node_id === selectedRef.current;
        const isStressed =
          stressedSet.has(node.node_id) || node.predicted_stress !== "healthy";
        const dim = focusStressedRef.current && !isStressed;
        const color = STRESS_COLORS[node.predicted_stress] ?? "#10b981";
        const radius = 0.52 + node.centrality_score * 0.32;

        const sphere = new THREE.Mesh(
          new THREE.SphereGeometry(radius, 24, 24),
          new THREE.MeshStandardMaterial({
            color,
            emissive: color,
            emissiveIntensity: dim ? 0.12 : isSelected ? 0.95 : 0.45,
            transparent: true,
            opacity: dim ? 0.28 : 0.96,
            roughness: 0.25,
          })
        );
        sphere.position.set(p.x, p.y, p.z);
        sphere.userData = { nodeId: node.node_id };
        nodeGroup.add(sphere);
        nodeMeshes.push(sphere);

        // Root stem to ground plane
        const stemGeo = new THREE.BufferGeometry().setFromPoints([
          new THREE.Vector3(p.x, 0, p.z),
          new THREE.Vector3(p.x, p.y, p.z),
        ]);
        nodeGroup.add(
          new THREE.Line(
            stemGeo,
            new THREE.LineBasicMaterial({
              color,
              transparent: true,
              opacity: dim ? 0.1 : 0.4,
            })
          )
        );

        // Mother tree golden/cyan halo
        if (node.is_mother_tree) {
          const ring = new THREE.Mesh(
            new THREE.RingGeometry(radius + 0.25, radius + 0.42, 32),
            new THREE.MeshBasicMaterial({
              color: "#38bdf8",
              side: THREE.DoubleSide,
              transparent: true,
              opacity: 0.85,
            })
          );
          ring.position.set(p.x, 0.04, p.z);
          ring.rotation.x = -Math.PI / 2;
          nodeGroup.add(ring);
        }

        // Selection ring
        if (isSelected) {
          const selRing = new THREE.Mesh(
            new THREE.RingGeometry(radius + 0.18, radius + 0.3, 32),
            new THREE.MeshBasicMaterial({
              color: "#f8fafc",
              side: THREE.DoubleSide,
            })
          );
          selRing.position.set(p.x, p.y, p.z);
          selRing.rotation.x = -Math.PI / 2;
          nodeGroup.add(selRing);
        }
      }

      // Contagion particles
      pulseGroup.clear();
      pulseMeta.length = 0;
      const vectors = contagionRef.current?.active_vectors ?? [];
      vectors.forEach((vec, idx) => {
        const p1 = posMap[vec.source];
        const p2 = posMap[vec.target];
        if (!p1 || !p2) return;
        const pMesh = new THREE.Mesh(
          new THREE.SphereGeometry(0.16, 12, 12),
          new THREE.MeshBasicMaterial({ color: "#fb7185" })
        );
        pulseGroup.add(pMesh);
        pulseMeta.push({
          mesh: pMesh,
          from: new THREE.Vector3(p1.x, p1.y, p1.z),
          to: new THREE.Vector3(p2.x, p2.y, p2.z),
          speed: 0.35 + vec.risk_transfer * 0.65,
          phase: idx * 0.27,
        });
      });
    };

    const animate = () => {
      animId = requestAnimationFrame(animate);
      const t = clock.getElapsedTime();

      const sig = JSON.stringify({
        s: selectedRef.current,
        f: focusStressedRef.current,
        b: showBboxRef.current,
        n: graphRef.current
          ? Object.values(graphRef.current.nodes).map((n) => [
              n.node_id,
              n.predicted_stress,
              n.early_warning_score,
            ])
          : [],
        v: contagionRef.current?.active_vectors.length ?? 0,
      });

      if (sig !== lastSignature) {
        lastSignature = sig;
        rebuildObjects();
      }

      for (const pm of pulseMeta) {
        const alpha = (t * pm.speed + pm.phase) % 1.0;
        pm.mesh.position.lerpVectors(pm.from, pm.to, alpha);
      }

      controls.update();
      renderer.render(scene, camera);
    };
    animate();

    return () => {
      cancelAnimationFrame(animId);
      window.removeEventListener("resize", handleResize);
      renderer.domElement.removeEventListener("pointermove", handlePointerMove);
      renderer.domElement.removeEventListener("click", handleClick);
      controls.dispose();
      renderer.dispose();
    };
  }, [webglFailed]);

  if (webglFailed) {
    // Graceful 2.5D SVG fallback if WebGL is unavailable
    const nodes = graph ? Object.values(graph.nodes) : [];
    return (
      <div className="relative h-full w-full overflow-hidden rounded-xl border border-slate-800 bg-[#070d14]">
        <div className="absolute left-3 top-3 z-10 rounded bg-slate-900/85 px-2.5 py-1 text-xs text-slate-300">
          2.5D Spatial Fallback (WebGL unavailable)
        </div>
        <svg viewBox="-12 -10 24 20" className="h-full w-full">
          {graph?.edges.map((edge) => {
            const p1 = projected[edge.source];
            const p2 = projected[edge.target];
            if (!p1 || !p2) return null;
            return (
              <line
                key={edge.edge_id}
                x1={p1.x}
                y1={p1.z}
                x2={p2.x}
                y2={p2.z}
                stroke={edge.kind === "mycorrhizal" ? "#2dd4bf" : "#475569"}
                strokeWidth={edge.kind === "mycorrhizal" ? 0.14 : 0.07}
                strokeOpacity={0.75}
              />
            );
          })}
          {nodes.map((node) => {
            const p = projected[node.node_id];
            if (!p) return null;
            const color = STRESS_COLORS[node.predicted_stress];
            return (
              <g
                key={node.node_id}
                onClick={() => onSelectNode(node.node_id)}
                className="cursor-pointer"
              >
                <circle
                  cx={p.x}
                  cy={p.z}
                  r={0.65 + node.centrality_score * 0.35}
                  fill={color}
                  stroke={node.node_id === selectedNodeId ? "#ffffff" : "#0f172a"}
                  strokeWidth={0.14}
                />
                <text
                  x={p.x}
                  y={p.z + 1.35}
                  textAnchor="middle"
                  fill="#cbd5e1"
                  fontSize="0.65"
                >
                  {node.node_id}
                </text>
              </g>
            );
          })}
        </svg>
      </div>
    );
  }

  return (
    <div className="relative h-full w-full overflow-hidden rounded-xl border border-slate-800 bg-[#070d14]">
      <div ref={mountRef} className="h-full w-full" />

      {/* Legend overlay */}
      <div className="pointer-events-none absolute left-3 top-3 flex flex-wrap gap-2 rounded-lg border border-slate-800/90 bg-slate-950/80 px-3 py-1.5 text-[11px] text-slate-300 backdrop-blur">
        {(Object.keys(STRESS_COLORS) as StressKind[]).map((kind) => (
          <span key={kind} className="flex items-center gap-1.5 uppercase">
            <span
              className="inline-block h-2.5 w-2.5 rounded-full"
              style={{ backgroundColor: STRESS_COLORS[kind] }}
            />
            {kind}
          </span>
        ))}
        <span className="ml-2 border-l border-slate-700 pl-2 text-cyan-300">
          ★ Ring = Mother Tree
        </span>
      </div>

      {/* Hover tooltip */}
      {hoveredNode && (
        <div className="pointer-events-none absolute bottom-3 left-3 rounded-lg border border-slate-700 bg-slate-950/90 px-3 py-2 text-xs text-slate-200 shadow-lg backdrop-blur">
          <div className="font-semibold text-cyan-300">
            {hoveredNode.node_id} {hoveredNode.is_mother_tree ? "★ MOTHER" : ""}
          </div>
          <div className="text-slate-400">{hoveredNode.species}</div>
          <div className="mt-1 flex gap-3">
            <span>Stress: {hoveredNode.predicted_stress.toUpperCase()}</span>
            <span>EWS: {(hoveredNode.early_warning_score * 100).toFixed(0)}%</span>
            <span>Contagion: {(hoveredNode.contagion_risk * 100).toFixed(0)}%</span>
          </div>
        </div>
      )}
    </div>
  );
}
