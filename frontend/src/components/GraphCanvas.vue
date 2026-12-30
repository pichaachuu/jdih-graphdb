<script setup>
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Network } from 'vis-network'
import { DataSet } from 'vis-data'

const props = defineProps({
  nodes: { type: Array, required: true },
  edges: { type: Array, required: true },
  hierarchical: { type: Boolean, default: false },
  focusedNodeId: { type: String, default: '' },
})

const emit = defineEmits(['select-node', 'select-edge', 'clear-selection'])

const containerRef = ref(null)
let network = null
let nodesDS = null
let edgesDS = null

const FONT_FAMILY = 'Plus Jakarta Sans, sans-serif'

const STATUS_COLORS = {
  berlaku: { background: '#16a34a', border: '#15803d', highlight: '#22c55e' },
  diubah: { background: '#d97706', border: '#b45309', highlight: '#f59e0b' },
  dicabut: { background: '#dc2626', border: '#b91c1c', highlight: '#ef4444' },
}

const EDGE_STYLES = {
  mencabut: { color: '#dc2626', dashes: [6, 4], width: 2.8, smooth: { type: 'curvedCCW', roundness: 0.28 } },
  mengubah: { color: '#d97706', dashes: false, width: 2.8, smooth: { type: 'curvedCW', roundness: 0.28 } },
  menetapkan: { color: '#1d4ed8', dashes: false, width: 2.8, smooth: { type: 'curvedCW', roundness: 0.2 } },
  dasar_hukum: { color: '#94a3b8', dashes: false, width: 1.3, smooth: { type: 'curvedCCW', roundness: 0.1 } },
  diterbitkan_oleh: { color: 'rgba(148, 163, 184, 0.45)', dashes: [2, 4], width: 1.0, smooth: { type: 'curvedCW', roundness: 0.08 } },
  membahas: { color: 'rgba(139, 92, 246, 0.35)', dashes: [2, 4], width: 1.0, smooth: { type: 'curvedCCW', roundness: 0.08 } },
  memiliki_chunk: { color: 'rgba(13, 148, 136, 0.45)', dashes: [2, 4], width: 1.1, smooth: { type: 'curvedCW', roundness: 0.06 } },
}

function mapNode(n) {
  if (n.group === 'instansi') {
    return {
      id: n.id,
      label: n.label,
      shape: 'box',
      margin: 8,
      level: 0,
      color: {
        background: '#0284c7',
        border: '#0369a1',
        highlight: { background: '#0369a1', border: '#0f2a5c' },
      },
      font: { color: '#ffffff', size: 12, face: FONT_FAMILY },
      title: `Instansi: ${n.label}`,
      raw: n,
    }
  }

  if (n.group === 'topik') {
    return {
      id: n.id,
      label: `#${n.key}`,
      shape: 'ellipse',
      level: 6,
      color: {
        background: '#7c3aed',
        border: '#6d28d9',
        highlight: { background: '#6d28d9', border: '#4c1d95' },
      },
      font: { color: '#ffffff', size: 11, face: FONT_FAMILY },
      title: `Topik: ${n.label}`,
      raw: n,
    }
  }

  if (n.group === 'chunk') {
    return {
      id: n.id,
      label: n.pasal || n.label,
      shape: 'diamond',
      size: 11,
      level: 7,
      color: {
        background: '#0d9488',
        border: '#0f766e',
        highlight: { background: '#14b8a6', border: '#050b10' },
      },
      font: {
        color: '#050b10',
        size: 10,
        face: FONT_FAMILY,
        strokeWidth: 2,
        strokeColor: '#f9f9f9',
      },
      title: `${n.pasal || 'Chunk'} (${n.peraturan_key})\n${(n.text || '').slice(0, 140)}...`,
      raw: n,
    }
  }

  const palette = STATUS_COLORS[n.status] || STATUS_COLORS.berlaku
  const sizeByHierarchy = { 1: 30, 2: 24, 3: 19, 4: 17, 5: 15 }

  return {
    id: n.id,
    label: n.key,
    shape: 'dot',
    size: sizeByHierarchy[n.tingkat_hierarki] || 18,
    level: n.tingkat_hierarki || 3,
    color: {
      background: palette.background,
      border: palette.border,
      highlight: { background: palette.highlight, border: '#050b10' },
    },
    borderWidth: 2,
    font: {
      color: '#050b10',
      size: 12,
      face: FONT_FAMILY,
      strokeWidth: 3,
      strokeColor: '#f9f9f9',
    },
    title: `${n.key} (${n.status})\n${n.judul}`,
    raw: n,
  }
}

function mapEdge(e) {
  const style = EDGE_STYLES[e.label] || {
    color: '#64748b',
    dashes: false,
    width: 1.4,
    smooth: { type: 'curvedCW', roundness: 0.12 },
  }
  const detailText = e.detail ? ` (${e.detail})` : ''
  const defaultLabel =
    e.label === 'mengubah' || e.label === 'mencabut' || e.label === 'menetapkan'
      ? e.label
      : ''
  const isStrong = defaultLabel !== ''

  return {
    id: e.id,
    from: e.from,
    to: e.to,
    label: defaultLabel,
    arrows: { to: { enabled: true, scaleFactor: isStrong ? 0.85 : 0.65 } },
    color: { color: style.color, highlight: style.color, hover: '#1d4ed8' },
    dashes: style.dashes,
    width: style.width,
    font: {
      color: isStrong ? '#050b10' : '#475569',
      size: isStrong ? 11 : 10,
      face: FONT_FAMILY,
      align: 'middle',
      strokeWidth: 3,
      strokeColor: '#f9f9f9',
    },
    smooth: style.smooth,
    title: `${e.label}${detailText}`,
    raw: e,
  }
}

function resetHighlight() {
  if (!nodesDS || !edgesDS) return
  nodesDS.update(props.nodes.map((n) => ({ ...mapNode(n), opacity: 1 })))
  edgesDS.update(props.edges.map((e) => mapEdge(e)))
}

function applyHighlight(selectedId) {
  if (!network || !nodesDS || !edgesDS || !selectedId) {
    resetHighlight()
    return
  }

  const connectedNodes = new Set([selectedId, ...network.getConnectedNodes(selectedId)])
  const connectedEdges = new Set(network.getConnectedEdges(selectedId))

  nodesDS.update(
    props.nodes.map((n) => {
      const mapped = mapNode(n)
      const isActive = connectedNodes.has(n.id)
      return {
        ...mapped,
        opacity: isActive ? 1 : 0.16,
        font: {
          ...mapped.font,
          color: isActive ? mapped.font.color : 'rgba(5, 11, 16, 0.18)',
        },
      }
    })
  )

  edgesDS.update(
    props.edges.map((e) => {
      const mapped = mapEdge(e)
      const isActive = connectedEdges.has(e.id)
      if (isActive) {
        return {
          ...mapped,
          label: e.label,
          width: Math.max(mapped.width, 2.2),
          color: {
            color: e.label === 'diterbitkan_oleh' ? '#0284c7' : e.label === 'membahas' ? '#7c3aed' : mapped.color.color,
            highlight: '#050b10',
            hover: '#1d4ed8',
          },
          font: {
            ...mapped.font,
            color: '#050b10',
            size: 11,
          },
        }
      }
      return {
        ...mapped,
        label: '',
        width: 0.8,
        color: { color: 'rgba(148, 163, 184, 0.12)', highlight: 'rgba(148, 163, 184, 0.12)' },
      }
    })
  )
}

function applyEdgeHighlight(edgeId) {
  if (!network || !nodesDS || !edgesDS || !edgeId) {
    resetHighlight()
    return
  }

  const edgeItem = edgesDS.get(edgeId)
  if (!edgeItem?.raw) return

  const activeNodes = new Set([edgeItem.raw.from, edgeItem.raw.to])

  nodesDS.update(
    props.nodes.map((n) => {
      const mapped = mapNode(n)
      const isActive = activeNodes.has(n.id)
      return {
        ...mapped,
        opacity: isActive ? 1 : 0.16,
        font: {
          ...mapped.font,
          color: isActive ? mapped.font.color : 'rgba(5, 11, 16, 0.18)',
        },
      }
    })
  )

  edgesDS.update(
    props.edges.map((e) => {
      const mapped = mapEdge(e)
      if (e.id === edgeId) {
        return {
          ...mapped,
          label: e.label,
          width: 3.4,
          color: {
            color:
              e.label === 'diterbitkan_oleh'
                ? '#0284c7'
                : e.label === 'membahas'
                  ? '#7c3aed'
                  : mapped.color.color,
            highlight: '#050b10',
            hover: '#1d4ed8',
          },
          font: {
            ...mapped.font,
            color: '#050b10',
            size: 12,
          },
        }
      }
      return {
        ...mapped,
        label: '',
        width: 0.8,
        color: { color: 'rgba(148, 163, 184, 0.12)', highlight: 'rgba(148, 163, 184, 0.12)' },
      }
    })
  )
}

function buildOptions(isHierarchical) {
  return {
    autoResize: true,
    interaction: {
      hover: true,
      tooltipDelay: 180,
      navigationButtons: false,
      keyboard: false,
    },
    layout: isHierarchical
      ? {
          hierarchical: {
            enabled: true,
            direction: 'UD',
            sortMethod: 'directed',
            levelSeparation: 115,
            nodeSpacing: 150,
            treeSpacing: 190,
          },
        }
      : {
          hierarchical: { enabled: false },
          improvedLayout: true,
        },
    physics: isHierarchical
      ? { enabled: false }
      : {
          enabled: true,
          solver: 'forceAtlas2Based',
          forceAtlas2Based: {
            gravitationalConstant: -55,
            centralGravity: 0.008,
            springLength: 145,
            springConstant: 0.06,
            damping: 0.45,
          },
          stabilization: { iterations: 180, updateInterval: 25 },
        },
  }
}

function renderGraph() {
  if (!containerRef.value) return
  if (network) {
    network.destroy()
    network = null
  }

  nodesDS = new DataSet(props.nodes.map(mapNode))
  edgesDS = new DataSet(props.edges.map(mapEdge))

  network = new Network(
    containerRef.value,
    { nodes: nodesDS, edges: edgesDS },
    buildOptions(props.hierarchical)
  )

  network.on('click', (params) => {
    if (params.nodes.length > 0) {
      const nodeId = params.nodes[0]
      const node = nodesDS.get(nodeId)
      applyHighlight(nodeId)
      if (node?.raw) {
        emit('select-node', node.raw)
      }
    } else if (params.edges.length > 0) {
      const edgeId = params.edges[0]
      const edge = edgesDS.get(edgeId)
      applyEdgeHighlight(edgeId)
      if (edge?.raw) {
        emit('select-edge', edge.raw)
      }
    } else {
      resetHighlight()
      emit('clear-selection')
    }
  })

  network.once('stabilizationIterationsDone', () => {
    network?.fit({ animation: { duration: 400, easingFunction: 'easeInOutQuad' } })
  })
}

function fitView() {
  resetHighlight()
  network?.fit({ animation: { duration: 350, easingFunction: 'easeInOutQuad' } })
}

function focusNode(nodeId) {
  if (!network || !nodesDS || !nodeId) return
  if (!nodesDS.get(nodeId)) return
  network.selectNodes([nodeId])
  applyHighlight(nodeId)
  network.focus(nodeId, {
    scale: 1.25,
    animation: { duration: 450, easingFunction: 'easeInOutQuad' },
  })
}

function focusEdge(edgeId) {
  if (!network || !edgesDS || !edgeId) return
  const edge = edgesDS.get(edgeId)
  if (!edge?.raw) return
  network.selectEdges([edgeId])
  applyEdgeHighlight(edgeId)
  network.fit({
    nodes: [edge.raw.from, edge.raw.to],
    animation: { duration: 450, easingFunction: 'easeInOutQuad' },
  })
}

defineExpose({ fitView, focusNode, focusEdge })

onMounted(() => {
  renderGraph()
})

watch(
  () => [props.nodes, props.edges, props.hierarchical],
  () => {
    renderGraph()
  },
  { deep: false }
)

watch(
  () => props.focusedNodeId,
  (newId) => {
    if (newId) focusNode(newId)
  }
)

onBeforeUnmount(() => {
  if (network) {
    network.destroy()
    network = null
  }
})
</script>

<template>
  <div ref="containerRef" class="graph-container"></div>
</template>
