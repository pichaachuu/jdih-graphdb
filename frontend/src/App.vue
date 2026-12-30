<script setup>
import { computed, onMounted, ref, watch } from 'vue'
import GraphCanvas from './components/GraphCanvas.vue'
import InspectorPanel from './components/InspectorPanel.vue'
import BorderlessSelect from './components/BorderlessSelect.vue'
import UploadVerifyModal from './components/UploadVerifyModal.vue'
import { fetchGraph, fetchKejanggalan, fetchBerpengaruh } from './api/jdihApi'

const loading = ref(true)
const errorMsg = ref('')

const rawNodes = ref([])
const rawEdges = ref([])
const kejanggalan = ref([])
const berpengaruh = ref([])

// Filter & UI states
const searchQuery = ref('')
const selectedJenis = ref('')
const selectedStatus = ref('')
const includeMeta = ref(true)
const includeChunks = ref(false)
const hierarchical = ref(false)

const selectedNode = ref(null)
const selectedEdge = ref(null)
const focusedNodeId = ref('')
const graphRef = ref(null)
const showUploadModal = ref(false)

const JENIS_OPTIONS = [
  { value: '', label: 'Semua Jenis' },
  { value: 'UUD', label: 'UUD' },
  { value: 'UU', label: 'UU' },
  { value: 'Perppu', label: 'Perppu' },
  { value: 'PP', label: 'PP' },
  { value: 'Perpres', label: 'Perpres' },
  { value: 'Permenaker', label: 'Permenaker' },
]

const STATUS_OPTIONS = [
  { value: '', label: 'Semua Status' },
  { value: 'berlaku', label: 'Berlaku' },
  { value: 'diubah', label: 'Diubah' },
  { value: 'dicabut', label: 'Dicabut' },
]

async function loadInitialData() {
  loading.value = true
  errorMsg.value = ''
  try {
    const [graphRes, kejRes, berpRes] = await Promise.all([
      fetchGraph(includeMeta.value, includeChunks.value),
      fetchKejanggalan(),
      fetchBerpengaruh(5),
    ])
    rawNodes.value = graphRes.nodes || []
    rawEdges.value = graphRes.edges || []
    kejanggalan.value = kejRes.kejanggalan || []
    berpengaruh.value = berpRes.peraturan || []
  } catch (err) {
    errorMsg.value = `Tidak bisa terhubung ke FastAPI backend (${err.message}). Pastikan ArangoDB dan uvicorn berjalan di port 8000.`
  } finally {
    loading.value = false
  }
}

async function reloadGraphOnly() {
  loading.value = true
  try {
    const graphRes = await fetchGraph(includeMeta.value, includeChunks.value)
    rawNodes.value = graphRes.nodes || []
    rawEdges.value = graphRes.edges || []
  } catch (err) {
    errorMsg.value = `Gagal memuat graph: ${err.message}`
  } finally {
    loading.value = false
  }
}

watch([includeMeta, includeChunks], () => {
  reloadGraphOnly()
})

const filteredNodes = computed(() => {
  const q = searchQuery.value.trim().toLowerCase()
  return rawNodes.value.filter((n) => {
    if (n.group !== 'peraturan') {
      return !selectedJenis.value && !selectedStatus.value
    }
    if (selectedJenis.value && n.jenis !== selectedJenis.value) return false
    if (selectedStatus.value && n.status !== selectedStatus.value) return false
    if (q) {
      const hay = `${n.key} ${n.judul || ''} ${n.jenis || ''}`.toLowerCase()
      return hay.includes(q)
    }
    return true
  })
})

const filteredEdges = computed(() => {
  const visibleIds = new Set(filteredNodes.value.map((n) => n.id))
  return rawEdges.value.filter((e) => visibleIds.has(e.from) && visibleIds.has(e.to))
})

function handleSelectNode(node) {
  selectedEdge.value = null
  selectedNode.value = node
}

function handleSelectEdge(edge) {
  selectedNode.value = null
  selectedEdge.value = edge
}

function handleClearSelection() {
  selectedNode.value = null
  selectedEdge.value = null
}

function handleFocusNode(nodeId) {
  const found = rawNodes.value.find((n) => n.id === nodeId)
  if (!found) return
  if (!filteredNodes.value.some((n) => n.id === nodeId)) {
    searchQuery.value = ''
    selectedJenis.value = ''
    selectedStatus.value = ''
  }
  selectedEdge.value = null
  selectedNode.value = found
  focusedNodeId.value = ''
  setTimeout(() => {
    focusedNodeId.value = nodeId
  }, 30)
}

function handleFocusPeraturan(key) {
  handleFocusNode(`peraturan/${key}`)
}

function handleFocusEdge(edge) {
  if (!edge) return
  selectedNode.value = null
  selectedEdge.value = edge
  graphRef.value?.focusEdge(edge.id)
}

function resetView() {
  searchQuery.value = ''
  selectedJenis.value = ''
  selectedStatus.value = ''
  selectedNode.value = null
  selectedEdge.value = null
  graphRef.value?.fitView()
}

onMounted(() => {
  loadInitialData()
})
</script>

<template>
  <div class="app-shell">
    <header class="topbar">
      <div class="brand">
        <span class="brand-mark"></span>
        <h1 class="brand-title">JDIH Knowledge Graph</h1>
      </div>

      <div class="controls">
        <input
          v-model="searchQuery"
          type="text"
          class="input-control"
          placeholder="Cari peraturan (mis: upah, uu-13)..."
        />

        <BorderlessSelect
          v-model="selectedJenis"
          :options="JENIS_OPTIONS"
          aria-label="Filter jenis peraturan"
        />

        <BorderlessSelect
          v-model="selectedStatus"
          :options="STATUS_OPTIONS"
          aria-label="Filter status peraturan"
        />

        <label class="toggle-chip">
          <input v-model="includeMeta" type="checkbox" />
          Instansi & Topik
        </label>

        <label class="toggle-chip">
          <input v-model="includeChunks" type="checkbox" />
          Chunk
        </label>

        <button
          class="btn"
          :class="{ active: hierarchical }"
          @click="hierarchical = !hierarchical"
        >
          {{ hierarchical ? 'Layout: Hierarki' : 'Layout: Network' }}
        </button>

        <button class="btn" @click="resetView">Reset View</button>

        <button class="btn active" @click="showUploadModal = true">
          Upload &amp; Verifikasi
        </button>
      </div>
    </header>

    <div v-if="errorMsg" class="alert-error">
      {{ errorMsg }}
    </div>

    <main class="workspace">
      <section class="graph-stage">
        <div v-if="loading" class="loading-overlay">Memuat Knowledge Graph...</div>

        <div class="stats-box">
          <span>Node tampil: <strong>{{ filteredNodes.length }}</strong></span>
          <span>Relasi tampil: <strong>{{ filteredEdges.length }}</strong></span>
        </div>

        <GraphCanvas
          ref="graphRef"
          :nodes="filteredNodes"
          :edges="filteredEdges"
          :hierarchical="hierarchical"
          :focused-node-id="focusedNodeId"
          @select-node="handleSelectNode"
          @select-edge="handleSelectEdge"
          @clear-selection="handleClearSelection"
        />

        <div class="legend-box">
          <div class="legend-row">
            <span class="legend-item">
              <span class="swatch" style="background: #16a34a"></span> Berlaku
            </span>
            <span class="legend-item">
              <span class="swatch" style="background: #d97706"></span> Diubah
            </span>
            <span class="legend-item">
              <span class="swatch" style="background: #dc2626"></span> Dicabut
            </span>
            <span class="legend-item">
              <span class="swatch square" style="background: #0284c7"></span> Instansi
            </span>
            <span class="legend-item">
              <span class="swatch" style="background: #7c3aed"></span> Topik
            </span>
            <span class="legend-item">
              <span class="swatch square" style="background: #0d9488"></span> Chunk
            </span>
          </div>
          <div class="legend-row">
            <span class="legend-item">
              <span class="line-swatch dashed"></span> mencabut
            </span>
            <span class="legend-item">
              <span class="line-swatch" style="background: #d97706"></span> mengubah
            </span>
            <span class="legend-item">
              <span class="line-swatch" style="background: #1d4ed8"></span> menetapkan
            </span>
            <span class="legend-item">
              <span class="line-swatch" style="background: #64748b"></span> dasar_hukum
            </span>
          </div>
        </div>
      </section>

      <InspectorPanel
        :selected-node="selectedNode"
        :selected-edge="selectedEdge"
        :all-nodes="rawNodes"
        :all-edges="rawEdges"
        :kejanggalan="kejanggalan"
        :berpengaruh="berpengaruh"
        @focus-peraturan="handleFocusPeraturan"
        @focus-node="handleFocusNode"
        @focus-edge="handleFocusEdge"
      />
    </main>

    <UploadVerifyModal
      v-if="showUploadModal"
      @close="showUploadModal = false"
      @committed="loadInitialData"
    />
  </div>
</template>
