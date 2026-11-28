import {
  Background,
  BackgroundVariant,
  Controls,
  MarkerType,
  MiniMap,
  ReactFlow,
  useEdgesState,
  useNodesState,
  useReactFlow,
  type Edge,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import { useEffect } from "react";

import { DependencyNode, type DependencyFlowNode, type DependencyNodeData } from "@/components/DependencyNode";
import { layoutGraph } from "@/features/architecture/layouts";
import type { ArchitectureGraph, GraphNode, LayoutKind } from "@/types/architecture";

const nodeTypes = { dependency: DependencyNode };

export function ArchitectureCanvas({
  graph,
  layout,
  onSelect,
  fitToken,
  highlight,
}: {
  graph: ArchitectureGraph;
  layout: LayoutKind;
  onSelect: (node: GraphNode | null) => void;
  fitToken: number;
  highlight?: Record<string, string> | undefined;
}) {
  const [nodes, setNodes, onNodesChange] = useNodesState<DependencyFlowNode>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const { fitView } = useReactFlow();

  useEffect(() => {
    const flowNodes: DependencyFlowNode[] = graph.nodes.map((n) => ({
      id: n.id,
      type: "dependency",
      data: {
        label: n.label,
        path: n.path,
        kind: n.kind,
        language: n.language,
        in_count: n.incoming_count,
        out_count: n.outgoing_count,
        file_count: n.file_count,
        parse_status: n.parse_status,
        highlight: (highlight && highlight[n.path]) || undefined,
        dim: Boolean(highlight && !highlight[n.path]),
      } satisfies DependencyNodeData,
      position: { x: 0, y: 0 },
    }));

    const flowEdges: Edge[] = graph.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      type: "smoothstep",
      markerEnd: { type: MarkerType.ArrowClosed, width: 14, height: 14, color: e.confidence === "confirmed" ? "#8C9BFA" : "#687181" },
      style: {
        stroke: e.confidence === "confirmed" ? "#8C9BFA" : "#687181",
        strokeWidth: e.confidence === "confirmed" ? 1.3 : 1,
        strokeDasharray: e.confidence === "confirmed" ? undefined : "4 3",
        opacity: 0.8,
      },
      label: e.count > 1 ? `${e.count}` : undefined,
    }));

    const positioned = layoutGraph(flowNodes, flowEdges, layout, graph.meta.focus ?? undefined) as DependencyFlowNode[];
    setNodes(positioned);
    setEdges(flowEdges);
    onSelect(null);
    const frame = requestAnimationFrame(() => void fitView({ padding: 0.2, duration: 250, maxZoom: 1.2 }));
    return () => cancelAnimationFrame(frame);
  }, [graph, layout, highlight, setNodes, setEdges, onSelect, fitView]);

  useEffect(() => {
    if (fitToken > 0) void fitView({ padding: 0.2, duration: 250, maxZoom: 1.2 });
  }, [fitToken, fitView]);

  return (
    <div className="min-h-0 flex-1 bg-bg">
      <ReactFlow
        nodes={nodes}
        edges={edges}
        onNodesChange={onNodesChange}
        onEdgesChange={onEdgesChange}
        nodeTypes={nodeTypes}
        onNodeClick={(_, node) => onSelect(graph.nodes.find((n) => n.id === node.id) ?? null)}
        onPaneClick={() => onSelect(null)}
        minZoom={0.1}
        maxZoom={2}
        onlyRenderVisibleElements
        fitView
        proOptions={{ hideAttribution: true }}
      >
        <Background variant={BackgroundVariant.Dots} gap={20} size={1} color="#2B303A" />
        <Controls showInteractive={false} position="bottom-left" />
        <MiniMap
          position="bottom-right"
          pannable
          zoomable
          nodeColor={(n) => (n.type === "dependency" ? "#2B303A" : "#687181")}
          maskColor="rgba(16,17,22,0.7)"
        />
      </ReactFlow>
    </div>
  );
}
