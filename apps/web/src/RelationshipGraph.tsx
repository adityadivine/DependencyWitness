import { useMemo, useState } from 'react';
import {
  buildRelationshipGraph,
  type GraphNodeKind,
} from './analysis';
import type { Investigation } from './investigations';

const NODE_KINDS: { value: GraphNodeKind | 'all'; label: string }[] = [
  { value: 'all', label: 'All node types' },
  { value: 'package', label: 'Package' },
  { value: 'repository', label: 'Repository' },
  { value: 'release', label: 'Release' },
  { value: 'snapshot', label: 'Snapshot' },
  { value: 'finding', label: 'Finding' },
  { value: 'experiment', label: 'Experiment' },
];

export function RelationshipGraph({ data }: { data: Investigation }) {
  const [kindFilter, setKindFilter] = useState<GraphNodeKind | 'all'>('all');
  const [selectedNodeId, setSelectedNodeId] = useState<string>('');
  const [viewMode, setViewMode] = useState<'both' | 'table'>('both');

  const graph = useMemo(() => buildRelationshipGraph(data), [data]);
  const evidenceMap = useMemo(
    () => new Map(data.evidence.map((item) => [item.id, item])),
    [data.evidence],
  );
  const nodeMap = useMemo(
    () => new Map(graph.nodes.map((node) => [node.id, node])),
    [graph.nodes],
  );

  const visibleNodes = useMemo(
    () =>
      kindFilter === 'all'
        ? graph.nodes
        : graph.nodes.filter((node) => node.kind === kindFilter),
    [graph.nodes, kindFilter],
  );
  const visibleNodeIds = useMemo(
    () => new Set(visibleNodes.map((node) => node.id)),
    [visibleNodes],
  );
  const visibleEdges = useMemo(
    () =>
      graph.edges.filter(
        (edge) => visibleNodeIds.has(edge.from) && visibleNodeIds.has(edge.to),
      ),
    [graph.edges, visibleNodeIds],
  );

  const selectedNode = nodeMap.get(selectedNodeId);
  const connectedEdges = selectedNode
    ? graph.edges.filter(
        (edge) => edge.from === selectedNode.id || edge.to === selectedNode.id,
      )
    : [];

  return (
    <section className="graph-section" aria-label="Relationship graph">
      <h3>Relationship graph</h3>
      <p>
        Bounded diagram connecting the investigated package, repositories,
        releases, manifest snapshots, findings and experiments. Select any node
        or use the table alternative below.
      </p>
      {graph.truncated && (
        <p role="status" className="graph-warning">
          Graph truncated to keep rendering responsive: showing{' '}
          {graph.nodes.length} of {graph.totalNodes} nodes and{' '}
          {graph.edges.length} of {graph.totalEdges} relationships.
        </p>
      )}
      <div className="graph-controls">
        <label>
          Filter node type{' '}
          <select
            value={kindFilter}
            onChange={(event) => {
              setKindFilter(event.target.value as GraphNodeKind | 'all');
              setSelectedNodeId('');
            }}
          >
            {NODE_KINDS.map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          onClick={() => setViewMode(viewMode === 'both' ? 'table' : 'both')}
        >
          {viewMode === 'both' ? 'Show table only' : 'Show diagram and table'}
        </button>
      </div>
      <p role="status" className="graph-status">
        Showing {visibleNodes.length} node(s) and {visibleEdges.length}{' '}
        relationship(s).
      </p>

      {viewMode === 'both' && visibleNodes.length > 0 && (
        <div className="graph-canvas-wrap">
          <svg
            className="graph-svg"
            viewBox={`0 0 ${graph.width} ${graph.height}`}
            role="group"
            aria-label={`Relationship graph with ${visibleNodes.length} nodes and ${visibleEdges.length} relationships`}
          >
            <title>DependencyWitness investigation relationship graph</title>
            <desc>
              Directed graph showing links between package, repositories,
              releases, snapshots, findings and experiments. An equivalent
              accessible table is rendered below.
            </desc>
            {visibleEdges.map((edge) => {
              const from = nodeMap.get(edge.from);
              const to = nodeMap.get(edge.to);
              if (!from || !to) return null;
              const highlighted =
                selectedNodeId !== '' &&
                (edge.from === selectedNodeId || edge.to === selectedNodeId);
              return (
                <line
                  key={edge.id}
                  x1={from.x}
                  y1={from.y}
                  x2={to.x}
                  y2={to.y}
                  className={
                    highlighted ? 'graph-edge highlighted' : 'graph-edge'
                  }
                />
              );
            })}
            {visibleNodes.map((node) => {
              const isSelected = node.id === selectedNodeId;
              return (
                <g
                  key={node.id}
                  transform={`translate(${node.x}, ${node.y})`}
                  className={`graph-node graph-node-${node.kind}${isSelected ? ' selected' : ''}`}
                  role="button"
                  tabIndex={0}
                  aria-pressed={isSelected}
                  aria-label={`${node.kind}: ${node.label}${node.sublabel ? ` (${node.sublabel})` : ''}`}
                  onClick={() =>
                    setSelectedNodeId(isSelected ? '' : node.id)
                  }
                  onKeyDown={(event) => {
                    if (event.key === 'Enter' || event.key === ' ') {
                      event.preventDefault();
                      setSelectedNodeId(isSelected ? '' : node.id);
                    }
                  }}
                >
                  <rect x={-74} y={-22} width={148} height={44} rx={6} />
                  <text
                    textAnchor="middle"
                    y={-3}
                    className="graph-node-label"
                  >
                    {node.label.length > 20
                      ? node.label.slice(0, 19) + '…'
                      : node.label}
                  </text>
                  <text
                    textAnchor="middle"
                    y={13}
                    className="graph-node-kind-text"
                  >
                    {node.kind}
                  </text>
                </g>
              );
            })}
          </svg>
        </div>
      )}

      {selectedNode && (
        <div
          className="matrix-evidence"
          role="region"
          aria-label="Selected graph node details"
        >
          <h4>
            {selectedNode.kind}: {selectedNode.label}
          </h4>
          {selectedNode.sublabel && <p>{selectedNode.sublabel}</p>}
          <p>{connectedEdges.length} connected relationship(s).</p>
          {selectedNode.evidenceIds.length > 0 && (
            <ul>
              {selectedNode.evidenceIds.map((id) => {
                const source = evidenceMap.get(id);
                return (
                  <li key={id}>
                    {source ? (
                      <>
                        {source.sourceUrl.startsWith('https://') ? (
                          <a
                            href={source.sourceUrl}
                            aria-label={`Source evidence ${id} for ${selectedNode.label}`}
                          >
                            Source
                          </a>
                        ) : (
                          <code>{source.sourceUrl}</code>
                        )}{' '}
                        · Retrieved {source.retrievedAt}
                      </>
                    ) : (
                      `Evidence ID: ${id}`
                    )}
                  </li>
                );
              })}
            </ul>
          )}
        </div>
      )}

      <h4>Accessible graph table</h4>
      {visibleNodes.length === 0 ? (
        <p>No nodes match the selected filter.</p>
      ) : (
        <div
          className="table"
          role="region"
          tabIndex={0}
          aria-label="Accessible relationship graph table"
        >
          <table>
            <thead>
              <tr>
                <th scope="col">Node</th>
                <th scope="col">Type</th>
                <th scope="col">Detail</th>
                <th scope="col">Connected</th>
                <th scope="col">Evidence</th>
              </tr>
            </thead>
            <tbody>
              {visibleNodes.map((node) => {
                const degree = graph.edges.filter(
                  (edge) => edge.from === node.id || edge.to === node.id,
                ).length;
                return (
                  <tr key={node.id}>
                    <td>
                      <button
                        type="button"
                        className="graph-table-btn"
                        aria-pressed={node.id === selectedNodeId}
                        onClick={() =>
                          setSelectedNodeId(
                            node.id === selectedNodeId ? '' : node.id,
                          )
                        }
                      >
                        {node.label}
                      </button>
                    </td>
                    <td>{node.kind}</td>
                    <td>{node.sublabel ?? '—'}</td>
                    <td>{degree}</td>
                    <td>{node.evidenceIds.length}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
