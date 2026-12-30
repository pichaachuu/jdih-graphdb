<script setup>
import { computed, ref, watch } from 'vue'
import {
  fetchStatus,
  fetchRiwayat,
  fetchDasarHukum,
  fetchDampak,
  fetchPeraturanByTopik,
  fetchPeraturanChunks,
} from '../api/jdihApi'

const props = defineProps({
  selectedNode: { type: Object, default: null },
  selectedEdge: { type: Object, default: null },
  allNodes: { type: Array, default: () => [] },
  allEdges: { type: Array, default: () => [] },
  kejanggalan: { type: Array, default: () => [] },
  berpengaruh: { type: Array, default: () => [] },
})

const emit = defineEmits(['focus-peraturan', 'focus-node', 'focus-edge'])

const activeTab = ref('detail')
const loadingDetail = ref(false)
const detailError = ref('')

const statusData = ref(null)
const riwayatData = ref(null)
const dasarHukumData = ref([])
const dampakData = ref([])
const topikPeraturan = ref([])
const peraturanChunks = ref([])
const expandedChunkKey = ref('')

const nodeMap = computed(() => {
  const map = new Map()
  for (const n of props.allNodes) {
    map.set(n.id, n)
  }
  return map
})

const edgeFromNode = computed(() =>
  props.selectedEdge ? nodeMap.value.get(props.selectedEdge.from) || null : null
)
const edgeToNode = computed(() =>
  props.selectedEdge ? nodeMap.value.get(props.selectedEdge.to) || null : null
)

const incomingEdges = computed(() => {
  if (!props.selectedNode) return []
  return props.allEdges.filter((e) => e.to === props.selectedNode.id)
})

const outgoingEdges = computed(() => {
  if (!props.selectedNode) return []
  return props.allEdges.filter((e) => e.from === props.selectedNode.id)
})

function nodeDisplayName(nodeId) {
  const n = nodeMap.value.get(nodeId)
  if (!n) return nodeId
  return n.group === 'peraturan' ? n.key : n.label
}

function edgeBadgeClass(label) {
  const map = {
    mengubah: 'badge-diubah',
    mencabut: 'badge-dicabut',
    menetapkan: 'badge-meta',
    dasar_hukum: 'badge-edge-dasar',
    diterbitkan_oleh: 'badge-edge-instansi',
    membahas: 'badge-edge-topik',
    memiliki_chunk: 'badge-berlaku',
  }
  return map[label] || 'badge-meta'
}

function edgeDetailLabel(label) {
  const map = {
    mengubah: 'Pasal / Ketentuan yang Diubah',
    mencabut: 'Cakupan Pencabutan',
    menetapkan: 'Jenis Aksi',
    dasar_hukum: 'Pasal / Dasar yang Dirujuk',
  }
  return map[label] || 'Keterangan'
}

function describeEdge(edge) {
  if (!edge) return ''
  const fromName = nodeDisplayName(edge.from)
  const toName = nodeDisplayName(edge.to)
  switch (edge.label) {
    case 'mengubah':
      return `${fromName} mengubah sebagian ketentuan pada ${toName}.`
    case 'mencabut':
      return `${fromName} mencabut keberlakuan ${toName}${edge.detail ? ` (${edge.detail})` : ''}.`
    case 'menetapkan':
      return `${fromName} menetapkan ${toName} menjadi Undang-Undang.`
    case 'dasar_hukum':
      return `${fromName} merujuk ${toName} sebagai dasar hukum (bagian Mengingat).`
    case 'diterbitkan_oleh':
      return `${fromName} diterbitkan oleh instansi ${toName}.`
    case 'membahas':
      return `${fromName} membahas topik ${toName}.`
    case 'memiliki_chunk':
      return `${fromName} memiliki potongan isi pasal ${toName} (edge struktural).`
    default:
      return `${fromName} terhubung (${edge.label}) ke ${toName}.`
  }
}

async function loadNodeDetail(node) {
  if (!node) return
  activeTab.value = 'detail'
  detailError.value = ''
  statusData.value = null
  riwayatData.value = null
  dasarHukumData.value = []
  dampakData.value = []
  topikPeraturan.value = []
  peraturanChunks.value = []
  expandedChunkKey.value = ''

  if (node.group === 'peraturan') {
    loadingDetail.value = true
    try {
      const [status, riwayat, dasar, dampak, chunksRes] = await Promise.all([
        fetchStatus(node.key),
        fetchRiwayat(node.key),
        fetchDasarHukum(node.key),
        fetchDampak(node.key),
        fetchPeraturanChunks(node.key).catch(() => ({ chunks: [] })),
      ])
      statusData.value = status
      riwayatData.value = riwayat
      dasarHukumData.value = dasar.dasar_hukum || []
      dampakData.value = dampak.terdampak || []
      peraturanChunks.value = chunksRes.chunks || []
    } catch (err) {
      detailError.value = `Gagal memuat detail peraturan: ${err.message}`
    } finally {
      loadingDetail.value = false
    }
  } else if (node.group === 'topik') {
    loadingDetail.value = true
    try {
      const res = await fetchPeraturanByTopik(node.key)
      topikPeraturan.value = res.peraturan || []
    } catch (err) {
      detailError.value = `Gagal memuat peraturan untuk topik: ${err.message}`
    } finally {
      loadingDetail.value = false
    }
  }
}

watch(
  () => props.selectedNode,
  (node) => {
    if (node) loadNodeDetail(node)
  },
  { immediate: true }
)

watch(
  () => props.selectedEdge,
  (edge) => {
    if (edge) activeTab.value = 'detail'
  }
)

function statusBadgeClass(status) {
  if (status === 'berlaku') return 'badge-berlaku'
  if (status === 'diubah') return 'badge-diubah'
  return 'badge-dicabut'
}
</script>

<template>
  <aside class="inspector">
    <div class="tab-bar">
      <button
        class="tab-btn"
        :class="{ active: activeTab === 'detail' }"
        @click="activeTab = 'detail'"
      >
        {{ selectedEdge ? 'Detail Relasi' : 'Detail Node' }}
      </button>
      <button
        class="tab-btn"
        :class="{ active: activeTab === 'analisis' }"
        @click="activeTab = 'analisis'"
      >
        Analisis ({{ kejanggalan.length }})
      </button>
    </div>

    <div class="inspector-body">
      <!-- TAB DETAIL -->
      <template v-if="activeTab === 'detail'">
        <!-- DETAIL EDGE / RELASI -->
        <template v-if="selectedEdge">
          <div class="card">
            <div class="list-item-head">
              <span class="node-key">Relasi / Edge</span>
              <span class="badge" :class="edgeBadgeClass(selectedEdge.label)">
                {{ selectedEdge.label }}
              </span>
            </div>
            <div class="node-judul">{{ describeEdge(selectedEdge) }}</div>

            <div class="meta-grid" v-if="selectedEdge.detail || selectedEdge.tanggal_berlaku">
              <div class="meta-item" v-if="selectedEdge.detail">
                <span>{{ edgeDetailLabel(selectedEdge.label) }}</span>
                {{ selectedEdge.detail }}
              </div>
              <div class="meta-item" v-if="selectedEdge.tanggal_berlaku">
                <span>Tanggal Berlaku</span>
                {{ selectedEdge.tanggal_berlaku }}
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-title"><span>Arah Relasi</span></div>

            <div
              class="list-item clickable"
              @click="emit('focus-node', selectedEdge.from)"
            >
              <div class="list-item-head">
                <span class="muted">Dari (Sumber)</span>
                <span class="node-key">{{ nodeDisplayName(selectedEdge.from) }}</span>
              </div>
              <div>{{ edgeFromNode?.judul || edgeFromNode?.label || selectedEdge.from }}</div>
            </div>

            <div class="edge-arrow-divider">↓ {{ selectedEdge.label }}</div>

            <div
              class="list-item clickable"
              @click="emit('focus-node', selectedEdge.to)"
            >
              <div class="list-item-head">
                <span class="muted">Ke (Target)</span>
                <span class="node-key">{{ nodeDisplayName(selectedEdge.to) }}</span>
              </div>
              <div>{{ edgeToNode?.judul || edgeToNode?.label || selectedEdge.to }}</div>
            </div>
          </div>
        </template>

        <div v-else-if="!selectedNode" class="empty-state">
          <h3>Pilih Node atau Garis Relasi</h3>
          <p>
            Klik salah satu <strong>node</strong> (peraturan, topik, instansi) untuk melihat
            detail &amp; analisis, atau klik langsung <strong>garis (edge)</strong> untuk
            melihat penjelasan relasi, pasal, dan tanggal berlakunya.
          </p>
        </div>

        <div v-else-if="loadingDetail" class="empty-state">
          <p>Memuat detail dari ArangoDB...</p>
        </div>

        <div v-else-if="detailError" class="alert-error">
          {{ detailError }}
        </div>

        <!-- DETAIL PERATURAN -->
        <template v-else-if="selectedNode.group === 'peraturan' && statusData">
          <div class="card">
            <div class="list-item-head">
              <span class="node-key">{{ statusData._key }}</span>
              <span class="badge" :class="statusBadgeClass(statusData.status)">
                {{ statusData.status }}
              </span>
            </div>
            <div class="node-judul">{{ statusData.judul }}</div>
            <div class="meta-grid">
              <div class="meta-item">
                <span>Jenis / Nomor</span>
                {{ statusData.jenis }} No. {{ statusData.nomor }}
              </div>
              <div class="meta-item">
                <span>Tahun / Berlaku</span>
                {{ statusData.tahun }} ({{ statusData.tanggal_berlaku || '-' }})
              </div>
            </div>
            <a
              v-if="selectedNode.url_sumber"
              :href="selectedNode.url_sumber"
              target="_blank"
              rel="noopener noreferrer"
              class="ext-link"
            >
              Buka Sumber di peraturan.bpk.go.id →
            </a>
          </div>

          <div class="card">
            <div class="card-title">
              <span>Relasi Langsung (Edges)</span>
              <span>{{ incomingEdges.length + outgoingEdges.length }}</span>
            </div>

            <template v-if="incomingEdges.length">
              <div class="edge-group-label">Relasi Masuk (←) • {{ incomingEdges.length }}</div>
              <div
                v-for="edge in incomingEdges"
                :key="edge.id"
                class="list-item clickable"
                @click="emit('focus-edge', edge)"
              >
                <div class="list-item-head">
                  <span class="node-key">{{ nodeDisplayName(edge.from) }}</span>
                  <span class="badge" :class="edgeBadgeClass(edge.label)">{{ edge.label }}</span>
                </div>
                <div class="muted">
                  {{ describeEdge(edge) }}
                </div>
                <div v-if="edge.detail" class="muted" style="margin-top: 2px">
                  {{ edge.detail }}
                </div>
              </div>
            </template>

            <template v-if="outgoingEdges.length">
              <div class="edge-group-label" style="margin-top: 10px">
                Relasi Keluar (→) • {{ outgoingEdges.length }}
              </div>
              <div
                v-for="edge in outgoingEdges"
                :key="edge.id"
                class="list-item clickable"
                @click="emit('focus-edge', edge)"
              >
                <div class="list-item-head">
                  <span class="badge" :class="edgeBadgeClass(edge.label)">{{ edge.label }}</span>
                  <span class="node-key">{{ nodeDisplayName(edge.to) }}</span>
                </div>
                <div class="muted">
                  {{ describeEdge(edge) }}
                </div>
                <div v-if="edge.detail" class="muted" style="margin-top: 2px">
                  {{ edge.detail }}
                </div>
              </div>
            </template>
          </div>

          <div class="card">
            <div class="card-title">
              <span>Riwayat Perubahan &amp; Pencabutan</span>
              <span>{{ riwayatData?.riwayat?.length || 0 }}</span>
            </div>
            <div v-if="!riwayatData?.riwayat?.length" class="muted">
              Belum ada perubahan atau pencabutan yang tercatat.
            </div>
            <div
              v-for="(item, idx) in riwayatData?.riwayat || []"
              :key="idx"
              class="list-item clickable"
              @click="emit('focus-peraturan', item.oleh_key)"
            >
              <div class="list-item-head">
                <strong class="node-key">{{ item.oleh_key }}</strong>
                <span class="badge badge-meta">{{ item.aksi }}</span>
              </div>
              <div class="muted">{{ item.detail }} • {{ item.tanggal_berlaku }}</div>
            </div>
          </div>

          <div class="card">
            <div class="card-title">
              <span>Rantai Dasar Hukum (Ke Atas)</span>
              <span>{{ dasarHukumData.length }}</span>
            </div>
            <div v-if="!dasarHukumData.length" class="muted">
              Tidak ada dasar hukum di atasnya (tingkat tertinggi).
            </div>
            <div
              v-for="item in dasarHukumData"
              :key="item._key"
              class="list-item clickable"
              @click="emit('focus-peraturan', item._key)"
            >
              <div class="list-item-head">
                <strong class="node-key">{{ item._key }}</strong>
                <span class="muted">Lompatan {{ item.jarak_lompatan }}</span>
              </div>
              <div>{{ item.judul }}</div>
              <div v-if="item.pasal_dirujuk" class="muted">
                Rujukan: {{ item.pasal_dirujuk }}
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-title">
              <span>Analisis Dampak Jika Dicabut (Ke Bawah)</span>
              <span>{{ dampakData.length }}</span>
            </div>
            <div v-if="!dampakData.length" class="muted">
              Tidak ada peraturan turunan yang bergantung pada peraturan ini.
            </div>
            <div
              v-for="item in dampakData"
              :key="item._key"
              class="list-item clickable"
              @click="emit('focus-peraturan', item._key)"
            >
              <div class="list-item-head">
                <strong class="node-key">{{ item._key }}</strong>
                <span
                  class="badge"
                  :class="item.status_saat_ini === 'dicabut' ? 'badge-dicabut' : 'badge-berlaku'"
                >
                  {{ item.status_saat_ini }}
                </span>
              </div>
              <div>{{ item.judul }}</div>
              <div class="muted">Jarak dampak: {{ item.jarak_dampak }} tingkat</div>
            </div>
          </div>

          <div v-if="peraturanChunks.length" class="card">
            <div class="card-title">
              <span>Isi Pasal / Chunks (ArangoDB)</span>
              <span>{{ peraturanChunks.length }}</span>
            </div>
            <div
              v-for="ch in peraturanChunks"
              :key="ch._key"
              class="list-item clickable"
              @click="expandedChunkKey = expandedChunkKey === ch._key ? '' : ch._key"
            >
              <div class="list-item-head">
                <strong class="node-key">{{ ch.pasal }}</strong>
                <span class="muted">{{ expandedChunkKey === ch._key ? 'Tutup' : 'Baca' }}</span>
              </div>
              <div class="muted" style="white-space: pre-wrap">
                {{ expandedChunkKey === ch._key ? ch.text : `${ch.text.slice(0, 140)}...` }}
              </div>
            </div>
          </div>
        </template>

        <!-- DETAIL CHUNK -->
        <template v-else-if="selectedNode.group === 'chunk'">
          <div class="card">
            <div class="list-item-head">
              <span class="node-key">{{ selectedNode.key }}</span>
              <span class="badge badge-berlaku">Chunk / Pasal</span>
            </div>
            <div class="node-judul">{{ selectedNode.pasal || selectedNode.label }}</div>
            <div class="muted" style="margin-bottom: 12px">
              Sumber: {{ selectedNode.source_filename || '-' }}
              <span v-if="selectedNode.content_hash"> • hash {{ selectedNode.content_hash }}</span>
            </div>
            <div
              v-if="selectedNode.peraturan_key"
              class="list-item clickable"
              @click="emit('focus-peraturan', selectedNode.peraturan_key)"
            >
              <div class="list-item-head">
                <span class="muted">Peraturan Induk</span>
                <strong class="node-key">{{ selectedNode.peraturan_key }} →</strong>
              </div>
            </div>
          </div>

          <div class="card">
            <div class="card-title"><span>Teks Lengkap Pasal</span></div>
            <div style="white-space: pre-wrap; font-size: 14px; line-height: 1.6">
              {{ selectedNode.text }}
            </div>
          </div>
        </template>

        <!-- DETAIL TOPIK -->
        <template v-else-if="selectedNode.group === 'topik'">
          <div class="card">
            <div class="list-item-head">
              <span class="node-key">topik/{{ selectedNode.key }}</span>
              <span class="badge badge-edge-topik">Topik</span>
            </div>
            <div class="node-judul">{{ selectedNode.label }}</div>
            <div class="muted">Total {{ topikPeraturan.length }} peraturan membahas topik ini.</div>
          </div>

          <div class="card">
            <div class="card-title"><span>Daftar Peraturan</span></div>
            <div
              v-for="p in topikPeraturan"
              :key="p._key"
              class="list-item clickable"
              @click="emit('focus-peraturan', p._key)"
            >
              <div class="list-item-head">
                <strong class="node-key">{{ p._key }}</strong>
                <span class="badge" :class="statusBadgeClass(p.status)">{{ p.status }}</span>
              </div>
              <div>{{ p.judul }}</div>
              <div class="muted">{{ p.instansi }} • {{ p.tahun }}</div>
            </div>
          </div>
        </template>

        <!-- DETAIL INSTANSI -->
        <template v-else>
          <div class="card">
            <div class="list-item-head">
              <span class="node-key">instansi/{{ selectedNode.key }}</span>
              <span class="badge badge-edge-instansi">Instansi</span>
            </div>
            <div class="node-judul">{{ selectedNode.label }}</div>
            <div class="muted">
              Instansi penerbit peraturan pada knowledge graph ketenagakerjaan.
            </div>
          </div>

          <div v-if="incomingEdges.length" class="card">
            <div class="card-title">
              <span>Peraturan yang Diterbitkan</span>
              <span>{{ incomingEdges.length }}</span>
            </div>
            <div
              v-for="edge in incomingEdges"
              :key="edge.id"
              class="list-item clickable"
              @click="emit('focus-node', edge.from)"
            >
              <div class="list-item-head">
                <span class="node-key">{{ nodeDisplayName(edge.from) }}</span>
                <span class="badge badge-edge-instansi">diterbitkan_oleh</span>
              </div>
              <div class="muted">{{ nodeMap.get(edge.from)?.judul }}</div>
            </div>
          </div>
        </template>
      </template>

      <!-- TAB ANALISIS -->
      <template v-else>
        <div class="card">
          <div class="card-title">
            <span>Deteksi Kejanggalan Hukum</span>
            <span>{{ kejanggalan.length }}</span>
          </div>
          <p class="muted" style="margin-bottom: 10px">
            Peraturan yang masih aktif, tetapi dasar hukum induknya sudah dicabut seluruhnya:
          </p>
          <div
            v-for="(item, idx) in kejanggalan"
            :key="idx"
            class="list-item clickable"
            @click="emit('focus-peraturan', item.peraturan_aktif)"
          >
            <div class="list-item-head">
              <strong class="node-key">{{ item.peraturan_aktif }}</strong>
              <span class="badge badge-dicabut">Induk Dicabut</span>
            </div>
            <div>{{ item.judul_aktif }}</div>
            <div class="muted" style="margin-top: 4px">
              Merujuk <strong>{{ item.induk_dicabut }}</strong> (dicabut oleh
              {{ item.induk_dicabut_oleh.map((x) => x._key).join(', ') }})
            </div>
          </div>
        </div>

        <div class="card">
          <div class="card-title">
            <span>Peraturan Paling Berpengaruh</span>
            <span>Top {{ berpengaruh.length }}</span>
          </div>
          <div
            v-for="item in berpengaruh"
            :key="item._key"
            class="list-item clickable"
            @click="emit('focus-peraturan', item._key)"
          >
            <div class="list-item-head">
              <strong class="node-key">{{ item._key }}</strong>
              <span class="badge badge-meta">{{ item.jumlah_peraturan_merujuk }} rujukan</span>
            </div>
            <div>{{ item.judul }}</div>
          </div>
        </div>
      </template>
    </div>
  </aside>
</template>
