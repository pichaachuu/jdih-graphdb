<script setup>
import { ref, watch } from 'vue'
import {
  fetchStatus,
  fetchRiwayat,
  fetchDasarHukum,
  fetchDampak,
  fetchPeraturanByTopik,
} from '../api/jdihApi'

const props = defineProps({
  selectedNode: { type: Object, default: null },
  kejanggalan: { type: Array, default: () => [] },
  berpengaruh: { type: Array, default: () => [] },
})

const emit = defineEmits(['focus-peraturan'])

const activeTab = ref('detail')
const loadingDetail = ref(false)
const detailError = ref('')

const statusData = ref(null)
const riwayatData = ref(null)
const dasarHukumData = ref([])
const dampakData = ref([])
const topikPeraturan = ref([])

async function loadNodeDetail(node) {
  if (!node) return
  activeTab.value = 'detail'
  detailError.value = ''
  statusData.value = null
  riwayatData.value = null
  dasarHukumData.value = []
  dampakData.value = []
  topikPeraturan.value = []

  if (node.group === 'peraturan') {
    loadingDetail.value = true
    try {
      const [status, riwayat, dasar, dampak] = await Promise.all([
        fetchStatus(node.key),
        fetchRiwayat(node.key),
        fetchDasarHukum(node.key),
        fetchDampak(node.key),
      ])
      statusData.value = status
      riwayatData.value = riwayat
      dasarHukumData.value = dasar.dasar_hukum || []
      dampakData.value = dampak.terdampak || []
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
        Detail Node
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
        <div v-if="!selectedNode" class="empty-state">
          <h3>Pilih Node di Graph</h3>
          <p>
            Klik salah satu node peraturan, topik, atau instansi untuk melihat
            status dinamis, riwayat perubahan, dasar hukum, serta analisis dampak.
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
              <span>Riwayat Perubahan & Pencabutan</span>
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
        </template>

        <!-- DETAIL TOPIK -->
        <template v-else-if="selectedNode.group === 'topik'">
          <div class="card">
            <div class="list-item-head">
              <span class="node-key">topik/{{ selectedNode.key }}</span>
              <span class="badge badge-meta">Topik</span>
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
              <span class="badge badge-meta">Instansi</span>
            </div>
            <div class="node-judul">{{ selectedNode.label }}</div>
            <div class="muted">
              Instansi penerbit peraturan pada knowledge graph ketenagakerjaan.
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
