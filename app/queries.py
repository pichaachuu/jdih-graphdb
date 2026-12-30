# 1. Cek status dinamis satu peraturan (tanpa kolom status manual)
QUERY_STATUS_PERATURAN = """
LET doc = DOCUMENT(CONCAT("peraturan/", @key))
FILTER doc != null
LET pencabut = (
  FOR v, e IN 1..1 INBOUND doc mencabut
    RETURN {
      _key: v._key,
      judul: v.judul,
      cakupan: e.cakupan,
      tanggal_berlaku: e.tanggal_berlaku
    }
)
LET pengubah = (
  FOR v, e IN 1..1 INBOUND doc mengubah
    SORT e.tanggal_berlaku ASC
    RETURN {
      _key: v._key,
      judul: v.judul,
      pasal: e.pasal,
      tanggal_berlaku: e.tanggal_berlaku
    }
)
LET dicabut_penuh = LENGTH(FOR p IN pencabut FILTER p.cakupan == "seluruhnya" RETURN 1) > 0
LET dicabut_sebagian = LENGTH(FOR p IN pencabut FILTER p.cakupan == "sebagian" RETURN 1) > 0
LET status = dicabut_penuh
  ? "dicabut"
  : (dicabut_sebagian ? "dicabut_sebagian" : (LENGTH(pengubah) > 0 ? "diubah" : "berlaku"))
RETURN {
  _key: doc._key,
  jenis: doc.jenis,
  nomor: doc.nomor,
  tahun: doc.tahun,
  judul: doc.judul,
  tanggal_berlaku: doc.tanggal_berlaku,
  status: status,
  dicabut_oleh: pencabut,
  diubah_oleh: pengubah
}
"""

# 2. Riwayat perubahan, pencabutan, dan penetapan suatu peraturan
QUERY_RIWAYAT_PERATURAN = """
LET doc = DOCUMENT(CONCAT("peraturan/", @key))
FILTER doc != null
LET aksi_masuk = (
  FOR v, e IN 1..1 INBOUND doc mengubah, mencabut, menetapkan
    RETURN {
      aksi: PARSE_IDENTIFIER(e._id).collection,
      oleh_key: v._key,
      oleh_judul: v.judul,
      tanggal_berlaku: e.tanggal_berlaku,
      detail: e.pasal != null ? e.pasal : (e.cakupan != null ? e.cakupan : "penetapan")
    }
)
LET sorted_riwayat = (
  FOR r IN aksi_masuk
    SORT r.tanggal_berlaku ASC
    RETURN r
)
RETURN {
  _key: doc._key,
  judul: doc.judul,
  tanggal_berlaku: doc.tanggal_berlaku,
  riwayat: sorted_riwayat
}
"""

# 3. Telusur rantai dasar hukum ke atas sampai UUD 1945 (OUTBOUND)
QUERY_DASAR_HUKUM = """
LET start_doc = DOCUMENT(CONCAT("peraturan/", @key))
FILTER start_doc != null
FOR v, e, p IN 1..5 OUTBOUND start_doc dasar_hukum
  OPTIONS { uniqueVertices: "global", bfs: true }
  SORT v.tingkat_hierarki ASC, v.tahun ASC
  RETURN {
    _key: v._key,
    judul: v.judul,
    tingkat_hierarki: v.tingkat_hierarki,
    jarak_lompatan: LENGTH(p.edges),
    pasal_dirujuk: e.pasal_dirujuk,
    jalur: p.vertices[*]._key
  }
"""

# 4. Analisis dampak jika peraturan X dicabut (INBOUND)
QUERY_ANALISIS_DAMPAK = """
LET start_doc = DOCUMENT(CONCAT("peraturan/", @key))
FILTER start_doc != null
FOR v, e, p IN 1..5 INBOUND start_doc dasar_hukum
  OPTIONS { uniqueVertices: "global", bfs: true }
  LET sudah_dicabut = LENGTH(
    FOR pencabut, ec IN 1..1 INBOUND v mencabut
      FILTER ec.cakupan == "seluruhnya"
      RETURN 1
  ) > 0
  SORT LENGTH(p.edges) ASC, v.tingkat_hierarki ASC
  RETURN {
    _key: v._key,
    judul: v.judul,
    tingkat_hierarki: v.tingkat_hierarki,
    jarak_dampak: LENGTH(p.edges),
    status_saat_ini: sudah_dicabut ? "dicabut" : "aktif",
    jalur_ketergantungan: REVERSE(p.vertices[*]._key)
  }
"""

# 5. Deteksi kejanggalan: peraturan aktif yang dasar hukumnya sudah dicabut
QUERY_DETEKSI_KEJANGGALAN = """
FOR p IN peraturan
  LET p_dicabut = LENGTH(
    FOR x, ex IN 1..1 INBOUND p mencabut
      FILTER ex.cakupan == "seluruhnya"
      RETURN 1
  ) > 0
  FILTER !p_dicabut
  FOR induk, e_dasar IN 1..1 OUTBOUND p dasar_hukum
    LET pencabut_induk = (
      FOR pencabut, ec IN 1..1 INBOUND induk mencabut
        FILTER ec.cakupan == "seluruhnya"
        RETURN {
          _key: pencabut._key,
          judul: pencabut.judul,
          tanggal_cabut: ec.tanggal_berlaku
        }
    )
    FILTER LENGTH(pencabut_induk) > 0
    SORT p.tingkat_hierarki ASC, p.tahun ASC
    RETURN {
      peraturan_aktif: p._key,
      judul_aktif: p.judul,
      induk_dicabut: induk._key,
      pasal_dirujuk: e_dasar.pasal_dirujuk,
      induk_dicabut_oleh: pencabut_induk
    }
"""

# 6. Peraturan paling berpengaruh (paling banyak dirujuk sebagai dasar hukum)
QUERY_PALING_BERPENGARUH = """
FOR p IN peraturan
  LET jumlah_rujukan_langsung = LENGTH(
    FOR v IN 1..1 INBOUND p dasar_hukum
      RETURN 1
  )
  FILTER jumlah_rujukan_langsung > 0
  SORT jumlah_rujukan_langsung DESC, p.tingkat_hierarki ASC
  LIMIT @limit
  RETURN {
    _key: p._key,
    judul: p.judul,
    jenis: p.jenis,
    tingkat_hierarki: p.tingkat_hierarki,
    jumlah_peraturan_merujuk: jumlah_rujukan_langsung
  }
"""

# 7. Cari peraturan berdasarkan topik lengkap dengan instansi & status dinamis
QUERY_PERATURAN_BY_TOPIK = """
LET topik_doc = DOCUMENT(CONCAT("topik/", @topik))
FILTER topik_doc != null
FOR p IN 1..1 INBOUND topik_doc membahas
  LET instansi = FIRST(FOR i IN 1..1 OUTBOUND p diterbitkan_oleh RETURN i.nama)
  LET dicabut = LENGTH(FOR v, e IN 1..1 INBOUND p mencabut FILTER e.cakupan == "seluruhnya" RETURN 1) > 0
  LET diubah = LENGTH(FOR v IN 1..1 INBOUND p mengubah RETURN 1) > 0
  LET status = dicabut ? "dicabut" : (diubah ? "diubah" : "berlaku")
  SORT p.tingkat_hierarki ASC, p.tahun ASC
  RETURN {
    _key: p._key,
    judul: p.judul,
    jenis: p.jenis,
    tahun: p.tahun,
    instansi: instansi,
    status: status
  }
"""
# 8. List & search peraturan (buat AI Agent cari _key dulu)
QUERY_LIST_PERATURAN = """
FOR p IN peraturan
  FILTER @q == "" OR CONTAINS(LOWER(p.judul), LOWER(@q)) OR CONTAINS(LOWER(p._key), LOWER(@q))
  FILTER @jenis == "" OR LOWER(p.jenis) == LOWER(@jenis)
  LET dicabut = LENGTH(FOR v, e IN 1..1 INBOUND p mencabut FILTER e.cakupan == "seluruhnya" RETURN 1) > 0
  LET diubah = LENGTH(FOR v IN 1..1 INBOUND p mengubah RETURN 1) > 0
  LET status = dicabut ? "dicabut" : (diubah ? "diubah" : "berlaku")
  SORT p.tingkat_hierarki ASC, p.tahun ASC
  RETURN {
    _key: p._key,
    jenis: p.jenis,
    nomor: p.nomor,
    tahun: p.tahun,
    judul: p.judul,
    tanggal_berlaku: p.tanggal_berlaku,
    tingkat_hierarki: p.tingkat_hierarki,
    url_sumber: p.url_sumber,
    status: status
  }
"""

# 9. Full graph data {nodes, edges} buat visualisasi web (vis-network / Cytoscape / React Flow)
QUERY_GRAPH_DATA = """
LET peraturan_nodes = (
  FOR p IN peraturan
    LET dicabut = LENGTH(FOR v, e IN 1..1 INBOUND p mencabut FILTER e.cakupan == "seluruhnya" RETURN 1) > 0
    LET diubah = LENGTH(FOR v IN 1..1 INBOUND p mengubah RETURN 1) > 0
    LET status = dicabut ? "dicabut" : (diubah ? "diubah" : "berlaku")
    RETURN {
      id: p._id,
      key: p._key,
      label: p._key,
      group: "peraturan",
      judul: p.judul,
      jenis: p.jenis,
      tahun: p.tahun,
      tingkat_hierarki: p.tingkat_hierarki,
      url_sumber: p.url_sumber,
      status: status
    }
)
LET instansi_nodes = @include_meta ? (
  FOR i IN instansi
    RETURN { id: i._id, key: i._key, label: i.nama, group: "instansi" }
) : []
LET topik_nodes = @include_meta ? (
  FOR t IN topik
    RETURN { id: t._id, key: t._key, label: t.nama, group: "topik" }
) : []
LET chunk_nodes = @include_chunks ? (
  FOR c IN chunk
    RETURN {
      id: c._id,
      key: c._key,
      label: c.pasal,
      group: "chunk",
      pasal: c.pasal,
      text: c.text,
      chunk_index: c.chunk_index,
      peraturan_key: c.peraturan_key,
      source_filename: c.source_filename,
      content_hash: c.content_hash
    }
) : []

LET e_mengubah = (FOR e IN mengubah RETURN { id: e._id, from: e._from, to: e._to, label: "mengubah", detail: e.pasal, tanggal_berlaku: e.tanggal_berlaku })
LET e_mencabut = (FOR e IN mencabut RETURN { id: e._id, from: e._from, to: e._to, label: "mencabut", detail: e.cakupan, tanggal_berlaku: e.tanggal_berlaku })
LET e_menetapkan = (FOR e IN menetapkan RETURN { id: e._id, from: e._from, to: e._to, label: "menetapkan", detail: "penetapan", tanggal_berlaku: e.tanggal_berlaku })
LET e_dasar = (FOR e IN dasar_hukum RETURN { id: e._id, from: e._from, to: e._to, label: "dasar_hukum", detail: e.pasal_dirujuk })
LET e_instansi = @include_meta ? (FOR e IN diterbitkan_oleh RETURN { id: e._id, from: e._from, to: e._to, label: "diterbitkan_oleh" }) : []
LET e_topik = @include_meta ? (FOR e IN membahas RETURN { id: e._id, from: e._from, to: e._to, label: "membahas" }) : []
LET e_chunks = @include_chunks ? (FOR e IN memiliki_chunk RETURN { id: e._id, from: e._from, to: e._to, label: "memiliki_chunk" }) : []

RETURN {
  nodes: UNION(peraturan_nodes, instansi_nodes, topik_nodes, chunk_nodes),
  edges: UNION(e_mengubah, e_mencabut, e_menetapkan, e_dasar, e_instansi, e_topik, e_chunks)
}
"""

# 11. Daftar chunk (pasal) milik satu peraturan di ArangoDB
QUERY_CHUNKS_BY_PERATURAN = """
LET doc = DOCUMENT(CONCAT("peraturan/", @key))
FILTER doc != null
FOR c IN 1..1 OUTBOUND doc memiliki_chunk
  FILTER @pasal == "" OR CONTAINS(LOWER(c.pasal), LOWER(@pasal)) OR CONTAINS(LOWER(c.text), LOWER(@pasal))
  SORT c.chunk_index ASC
  RETURN {
    _key: c._key,
    chunk_index: c.chunk_index,
    pasal: c.pasal,
    text: c.text,
    source_filename: c.source_filename,
    content_hash: c.content_hash,
    qdrant_point_id: c.qdrant_point_id
  }
"""

# 10. Daftar semua topik beserta jumlah peraturannya
QUERY_LIST_TOPIK = """
FOR t IN topik
  LET jumlah_peraturan = LENGTH(
    FOR p IN 1..1 INBOUND t membahas
      RETURN 1
  )
  SORT jumlah_peraturan DESC, t._key ASC
  RETURN {
    _key: t._key,
    nama: t.nama,
    jumlah_peraturan: jumlah_peraturan
  }
"""
