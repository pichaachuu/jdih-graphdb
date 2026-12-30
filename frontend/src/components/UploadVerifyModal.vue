<script setup>
import { computed, onMounted, ref } from 'vue'
import {
  fetchIngestStatus,
  fetchDrafts,
  uploadPdfForIngest,
  commitDraft,
  deleteDraft,
} from '../api/jdihApi'

const emit = defineEmits(['close', 'committed'])

const activeTab = ref('upload')
const statusInfo = ref(null)
const drafts = ref([])
const selectedDraftId = ref('')

// Upload form
const selectedFile = ref(null)
const urlSumber = ref('')
const uploading = ref(false)
const uploadError = ref('')
const uploadSuccess = ref('')

// Review / edit form
const editForm = ref(null)
const committing = ref(false)
const reviewMsg = ref('')
const reviewErr = ref('')

const EDGE_TYPES = [
  'mengubah',
  'mencabut',
  'menetapkan',
  'dasar_hukum',
  'diterbitkan_oleh',
  'membahas',
]

const pendingCount = computed(
  () => drafts.value.filter((d) => d.status === 'pending_review').length
)

const selectedDraft = computed(
  () => drafts.value.find((d) => d.draft_id === selectedDraftId.value) || null
)

async function loadState() {
  try {
    const [st, dr] = await Promise.all([fetchIngestStatus(), fetchDrafts()])
    statusInfo.value = st
    drafts.value = dr.drafts || []
    if (!selectedDraftId.value && drafts.value.length > 0) {
      selectDraft(drafts.value[0])
    }
  } catch (err) {
    uploadError.value = `Gagal memuat status ingestion: ${err.message}`
  }
}

function selectDraft(draft) {
  selectedDraftId.value = draft.draft_id
  reviewMsg.value = ''
  reviewErr.value = ''
  const ext = draft.extraction || {}
  editForm.value = {
    peraturan: { ...(ext.peraturan || {}) },
    instansi_key: ext.instansi_key || 'pemerintah-pusat',
    instansi_nama: ext.instansi_nama || 'Pemerintah Pusat',
    topik_keys: [...(ext.topik_keys || [])],
    relations: (ext.relations || []).map((r) => ({ ...r })),
  }
}

function onFileChange(event) {
  const f = event.target.files?.[0] || null
  selectedFile.value = f
  uploadError.value = ''
  uploadSuccess.value = ''
}

async function handleUpload() {
  if (!selectedFile.value) {
    uploadError.value = 'Pilih file PDF peraturan terlebih dahulu.'
    return
  }
  uploading.value = true
  uploadError.value = ''
  uploadSuccess.value = ''
  try {
    const draft = await uploadPdfForIngest(selectedFile.value, urlSumber.value.trim())
    uploadSuccess.value = `Berhasil! ${draft.total_chunks} chunk masuk ke Qdrant & kandidat entitas/relasi siap diverifikasi.`
    selectedFile.value = null
    urlSumber.value = ''
    await loadState()
    selectDraft(draft)
    activeTab.value = 'verify'
  } catch (err) {
    uploadError.value = err.message
  } finally {
    uploading.value = false
  }
}

function addEmptyRelation() {
  if (!editForm.value) return
  const pKey = editForm.value.peraturan?.key || 'peraturan-baru'
  editForm.value.relations.push({
    edge_type: 'dasar_hukum',
    from_id: `peraturan/${pKey}`,
    to_id: 'peraturan/uu-13-2003',
    detail: '',
    tanggal_berlaku: editForm.value.peraturan?.tanggal_berlaku || '',
    evidence: 'Ditambahkan manual saat verifikasi',
    approved: true,
  })
}

async function handleCommit() {
  if (!selectedDraft.value || !editForm.value) return
  committing.value = true
  reviewErr.value = ''
  reviewMsg.value = ''
  try {
    const res = await commitDraft(selectedDraft.value.draft_id, editForm.value)
    reviewMsg.value = `Tersimpan ke Graph! Node '${res.committed_peraturan}' & ${res.committed_edges} relasi terverifikasi.`
    await loadState()
    emit('committed')
  } catch (err) {
    reviewErr.value = `Gagal commit ke graph: ${err.message}`
  } finally {
    committing.value = false
  }
}

async function handleDelete() {
  if (!selectedDraft.value) return
  committing.value = true
  reviewErr.value = ''
  try {
    await deleteDraft(selectedDraft.value.draft_id)
    selectedDraftId.value = ''
    editForm.value = null
    await loadState()
  } catch (err) {
    reviewErr.value = `Gagal menghapus draft: ${err.message}`
  } finally {
    committing.value = false
  }
}

onMounted(() => {
  loadState()
})
</script>

<template>
  <div class="modal-backdrop" @click.self="emit('close')">
    <div class="modal-shell">
      <div class="modal-header">
        <div>
          <h2 class="modal-title">Upload PDF &amp; Verifikasi GraphRAG</h2>
          <div class="modal-status-row" v-if="statusInfo">
            <span
              class="badge"
              :class="statusInfo.openai_configured ? 'badge-berlaku' : 'badge-diubah'"
            >
              {{
                statusInfo.openai_configured
                  ? 'OpenAI Live'
                  : 'Fallback Mode (Menunggu OPENAI_API_KEY)'
              }}
            </span>
            <span
              class="badge"
              :class="statusInfo.qdrant?.connected ? 'badge-berlaku' : 'badge-dicabut'"
            >
              {{
                statusInfo.qdrant?.connected
                  ? `Qdrant Aktif (${statusInfo.qdrant.total_chunks} chunks)`
                  : 'Qdrant Offline'
              }}
            </span>
          </div>
        </div>
        <button type="button" class="btn-light" @click="emit('close')">Tutup</button>
      </div>

      <div class="tab-bar">
        <button
          class="tab-btn"
          :class="{ active: activeTab === 'upload' }"
          @click="activeTab = 'upload'"
        >
          1. Upload PDF (Chunk + Qdrant + Ekstrak)
        </button>
        <button
          class="tab-btn"
          :class="{ active: activeTab === 'verify' }"
          @click="activeTab = 'verify'"
        >
          2. Verifikasi Manusia ({{ pendingCount }} menunggu)
        </button>
      </div>

      <div class="modal-body">
        <!-- TAB 1: UPLOAD -->
        <template v-if="activeTab === 'upload'">
          <div class="card">
            <div class="card-title"><span>Upload Dokumen Peraturan (PDF)</span></div>
            <p class="muted" style="margin-bottom: 16px">
              PDF akan diekstrak teksnya, dipotong dengan <strong>Hybrid Pasal + Semantic Chunking</strong>,
              di-embed ke <strong>Qdrant</strong>, lalu kandidat entitas &amp; relasinya diekstrak ke
              daftar <strong>Verifikasi Manusia</strong> sebelum masuk ke Graph ArangoDB.
            </p>

            <div class="form-field">
              <label>File PDF Peraturan</label>
              <input type="file" accept=".pdf" class="field-input" @change="onFileChange" />
            </div>

            <div class="form-field">
              <label>URL Sumber (opsional, misal link peraturan.bpk.go.id)</label>
              <input
                v-model="urlSumber"
                type="text"
                class="field-input"
                placeholder="https://peraturan.bpk.go.id/Details/..."
              />
            </div>

            <div v-if="uploadError" class="alert-error" style="margin: 12px 0">
              {{ uploadError }}
            </div>
            <div v-if="uploadSuccess" class="alert-success" style="margin: 12px 0">
              {{ uploadSuccess }}
            </div>

            <button
              type="button"
              class="btn-primary"
              :disabled="uploading || !selectedFile"
              @click="handleUpload"
            >
              {{ uploading ? 'Memproses PDF & Mengirim ke Qdrant...' : 'Proses PDF Sekarang' }}
            </button>
          </div>
        </template>

        <!-- TAB 2: VERIFIKASI MANUSIA -->
        <template v-else>
          <div v-if="!drafts.length" class="empty-state">
            <h3>Belum Ada Draft</h3>
            <p>Upload file PDF di tab pertama untuk mulai mengekstrak kandidat entitas &amp; relasi.</p>
          </div>

          <div v-else class="verify-grid">
            <div class="draft-list">
              <div
                v-for="d in drafts"
                :key="d.draft_id"
                class="list-item clickable"
                :class="{ 'is-selected': d.draft_id === selectedDraftId }"
                @click="selectDraft(d)"
              >
                <div class="list-item-head">
                  <strong class="node-key">{{ d.extraction?.peraturan?.key || d.draft_id }}</strong>
                  <span
                    class="badge"
                    :class="d.status === 'approved' ? 'badge-berlaku' : 'badge-diubah'"
                  >
                    {{ d.status === 'approved' ? 'Approved' : 'Pending' }}
                  </span>
                </div>
                <div class="muted">{{ d.source_filename }} • {{ d.total_chunks }} chunks</div>
              </div>
            </div>

            <div v-if="selectedDraft && editForm" class="draft-editor">
              <div v-if="reviewErr" class="alert-error" style="margin: 0 0 12px">{{ reviewErr }}</div>
              <div v-if="reviewMsg" class="alert-success" style="margin: 0 0 12px">{{ reviewMsg }}</div>

              <div class="card">
                <div class="card-title">
                  <span>Kandidat Entitas Peraturan (Vertex)</span>
                  <span class="muted">Mode: {{ selectedDraft.extract_mode }}</span>
                </div>
                <div class="form-grid-2">
                  <div class="form-field">
                    <label>_key (format jenis-nomor-tahun)</label>
                    <input v-model="editForm.peraturan.key" class="field-input" />
                  </div>
                  <div class="form-field">
                    <label>Jenis (UUD/UU/Perppu/PP/Perpres/Permenaker)</label>
                    <input v-model="editForm.peraturan.jenis" class="field-input" />
                  </div>
                  <div class="form-field">
                    <label>Nomor</label>
                    <input v-model="editForm.peraturan.nomor" class="field-input" />
                  </div>
                  <div class="form-field">
                    <label>Tahun</label>
                    <input v-model.number="editForm.peraturan.tahun" type="number" class="field-input" />
                  </div>
                  <div class="form-field">
                    <label>Tanggal Berlaku (YYYY-MM-DD)</label>
                    <input v-model="editForm.peraturan.tanggal_berlaku" class="field-input" />
                  </div>
                  <div class="form-field">
                    <label>Tingkat Hierarki (1–5)</label>
                    <input
                      v-model.number="editForm.peraturan.tingkat_hierarki"
                      type="number"
                      min="1"
                      max="5"
                      class="field-input"
                    />
                  </div>
                </div>
                <div class="form-field">
                  <label>Judul Lengkap Peraturan</label>
                  <input v-model="editForm.peraturan.judul" class="field-input" />
                </div>
              </div>

              <div class="card">
                <div class="card-title">
                  <span>Verifikasi Kandidat Relasi (Edges) — {{ editForm.relations.length }}</span>
                  <button type="button" class="btn-light" @click="addEmptyRelation">
                    + Tambah Relasi
                  </button>
                </div>

                <div
                  v-for="(rel, idx) in editForm.relations"
                  :key="idx"
                  class="rel-review-item"
                  :class="{ 'rel-rejected': !rel.approved }"
                >
                  <div class="rel-review-top">
                    <label class="approve-check">
                      <input v-model="rel.approved" type="checkbox" />
                      <strong>{{ rel.approved ? 'Setujui' : 'Ditolak' }}</strong>
                    </label>
                    <select v-model="rel.edge_type" class="field-input-sm">
                      <option v-for="t in EDGE_TYPES" :key="t" :value="t">{{ t }}</option>
                    </select>
                  </div>

                  <div class="form-grid-2" style="margin-top: 8px">
                    <input v-model="rel.from_id" class="field-input" placeholder="from_id (peraturan/...)" />
                    <input v-model="rel.to_id" class="field-input" placeholder="to_id (peraturan/...)" />
                  </div>

                  <div style="margin-top: 6px">
                    <input
                      v-model="rel.detail"
                      class="field-input"
                      placeholder="Detail (pasal / cakupan / pasal dirujuk)"
                    />
                  </div>

                  <div v-if="rel.evidence" class="evidence-box">
                    Bukti PDF: {{ rel.evidence }}
                  </div>
                </div>
              </div>

              <div class="modal-actions">
                <button
                  type="button"
                  class="btn-danger"
                  :disabled="committing"
                  @click="handleDelete"
                >
                  Hapus Draft &amp; Chunk
                </button>
                <button
                  type="button"
                  class="btn-primary"
                  :disabled="committing"
                  @click="handleCommit"
                >
                  {{ committing ? 'Menyimpan ke ArangoDB...' : 'Simpan ke Graph (Commit)' }}
                </button>
              </div>
            </div>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
