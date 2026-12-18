export type ExamCategory = "TWK" | "TIU" | "TKP";

export interface PracticeOption {
  id: string;
  text: string;
  score: number;
}

export interface PracticeQuestion {
  id: string;
  category: ExamCategory;
  topic: string;
  subtopic?: string;
  skills?: string[];
  difficulty: "Mudah" | "Menengah" | "Sulit";
  prompt: string;
  options: PracticeOption[];
  explanation: string;
}

const standardOptions = (correct: string, texts: [string, string, string, string, string]): PracticeOption[] =>
  texts.map((text, index) => ({
    id: String.fromCharCode(65 + index),
    text,
    score: String.fromCharCode(65 + index) === correct ? 5 : 0,
  }));

export const QUESTION_BANK: PracticeQuestion[] = [
  {
    id: "twk-001", category: "TWK", topic: "Pancasila", subtopic: "Sila ketiga dan persatuan", skills: ["pancasila","persatuan","keberagaman"], difficulty: "Mudah",
    prompt: "Sikap yang paling mencerminkan sila ketiga Pancasila dalam kehidupan di lingkungan yang beragam adalah ...",
    options: standardOptions("C", ["Mengutamakan kepentingan kelompok sendiri", "Memaksakan kebiasaan pribadi kepada orang lain", "Bekerja sama tanpa membedakan suku dan agama", "Menghindari orang yang berbeda pandangan", "Menyerahkan semua urusan kepada pemimpin"]),
    explanation: "Sila ketiga, Persatuan Indonesia, menekankan persatuan di tengah keberagaman. Kerja sama yang inklusif memperkuat persatuan tanpa menghapus perbedaan."
  },
  {
    id: "twk-002", category: "TWK", topic: "UUD 1945", subtopic: "Kedaulatan rakyat", skills: ["konstitusi","kedaulatan","lembaga-negara"], difficulty: "Menengah",
    prompt: "Menurut UUD Negara Republik Indonesia Tahun 1945, kedaulatan berada di tangan rakyat dan dilaksanakan menurut ...",
    options: standardOptions("B", ["Keputusan presiden", "Undang-Undang Dasar", "Keputusan partai politik", "Ketetapan pemerintah daerah", "Kebiasaan lembaga negara"]),
    explanation: "Pasal 1 ayat (2) UUD 1945 menyatakan bahwa kedaulatan berada di tangan rakyat dan dilaksanakan menurut Undang-Undang Dasar."
  },
  {
    id: "twk-003", category: "TWK", topic: "Bhinneka Tunggal Ika", subtopic: "Makna Bhinneka Tunggal Ika", skills: ["keberagaman","persatuan","toleransi"], difficulty: "Mudah",
    prompt: "Makna Bhinneka Tunggal Ika yang tepat adalah ...",
    options: standardOptions("D", ["Semua warga harus memiliki budaya yang sama", "Perbedaan harus dihilangkan demi persatuan", "Kepentingan daerah selalu di atas kepentingan nasional", "Berbeda-beda tetapi tetap satu", "Persatuan hanya berlaku bagi kelompok mayoritas"]),
    explanation: "Bhinneka Tunggal Ika berarti berbeda-beda tetapi tetap satu. Semboyan ini mengakui keberagaman sebagai bagian dari identitas bangsa."
  },
  {
    id: "twk-004", category: "TWK", topic: "Integritas", subtopic: "Pelaporan pelanggaran", skills: ["integritas","akuntabilitas","anti-korupsi"], difficulty: "Menengah",
    prompt: "Seorang aparatur mengetahui rekan kerjanya memanipulasi data pelayanan. Tindakan paling tepat adalah ...",
    options: standardOptions("A", ["Melaporkan melalui mekanisme resmi dengan bukti yang relevan", "Menyebarkan tuduhan di media sosial", "Membiarkan karena bukan tanggung jawabnya", "Mengubah data lain agar terlihat seimbang", "Meminta imbalan agar tidak melapor"]),
    explanation: "Integritas menuntut kejujuran dan tanggung jawab. Dugaan pelanggaran perlu ditangani melalui saluran resmi, berdasarkan fakta, dan dengan menjaga kerahasiaan yang diperlukan."
  },
  {
    id: "tiu-001", category: "TIU", topic: "Deret Angka", subtopic: "Pola perkalian", skills: ["deret-angka","pola-bilangan","penalaran-kuantitatif"], difficulty: "Mudah",
    prompt: "Tentukan angka berikutnya dari deret 3, 6, 12, 24, ...",
    options: standardOptions("E", ["30", "36", "42", "45", "48"]),
    explanation: "Setiap angka dikalikan 2. Setelah 24, hasilnya adalah 24 × 2 = 48."
  },
  {
    id: "tiu-002", category: "TIU", topic: "Aritmetika", subtopic: "Perbandingan berbalik nilai", skills: ["aritmetika","perbandingan","penalaran-kuantitatif"], difficulty: "Menengah",
    prompt: "Sebuah pekerjaan selesai dalam 12 hari oleh 6 orang dengan kemampuan sama. Jika dikerjakan 8 orang, berapa hari yang diperlukan dengan produktivitas tetap?",
    options: standardOptions("C", ["6 hari", "8 hari", "9 hari", "10 hari", "16 hari"]),
    explanation: "Beban kerja tetap: 6 × 12 = 72 orang-hari. Dengan 8 orang, waktu = 72 ÷ 8 = 9 hari."
  },
  {
    id: "tiu-003", category: "TIU", topic: "Analogi", subtopic: "Hubungan alat dan fungsi", skills: ["analogi","relasi-kata","penalaran-verbal"], difficulty: "Mudah",
    prompt: "Kompas : Arah memiliki hubungan yang paling dekat dengan ...",
    options: standardOptions("A", ["Termometer : Suhu", "Jam : Jarak", "Peta : Berat", "Kamera : Kecepatan", "Mikroskop : Waktu"]),
    explanation: "Kompas merupakan alat untuk mengetahui arah, sebagaimana termometer merupakan alat untuk mengukur suhu."
  },
  {
    id: "tiu-004", category: "TIU", topic: "Silogisme", subtopic: "Kesimpulan deduktif", skills: ["silogisme","logika-deduktif","kuantor"], difficulty: "Sulit",
    prompt: "Semua arsip digital memiliki salinan cadangan. Sebagian dokumen kantor adalah arsip digital. Kesimpulan yang pasti benar adalah ...",
    options: standardOptions("D", ["Semua dokumen kantor memiliki salinan cadangan", "Tidak ada dokumen kantor yang dicadangkan", "Semua salinan cadangan adalah dokumen kantor", "Sebagian dokumen kantor memiliki salinan cadangan", "Sebagian arsip digital bukan dokumen kantor"]),
    explanation: "Sebagian dokumen kantor termasuk arsip digital, dan seluruh arsip digital memiliki salinan cadangan. Jadi sebagian dokumen kantor pasti memiliki salinan cadangan."
  },
  {
    id: "tkp-001", category: "TKP", topic: "Pelayanan Publik", subtopic: "Pendampingan pengguna layanan", skills: ["empati","aksesibilitas","orientasi-pelayanan"], difficulty: "Menengah",
    prompt: "Seorang warga lanjut usia kesulitan memahami prosedur layanan digital. Antrean sedang ramai. Apa yang Anda lakukan?",
    options: [
      { id: "A", text: "Meminta warga membaca petunjuk sendiri agar antrean tidak tertunda.", score: 1 },
      { id: "B", text: "Meminta warga kembali ketika suasana lebih sepi.", score: 2 },
      { id: "C", text: "Menjelaskan langkah utama secara singkat dan memastikan warga dapat melanjutkan.", score: 5 },
      { id: "D", text: "Mengambil alih seluruh proses tanpa menjelaskan apa pun.", score: 3 },
      { id: "E", text: "Meminta warga lain yang sedang mengantre untuk membantu.", score: 2 }
    ],
    explanation: "Pelayanan publik yang baik tetap mengutamakan aksesibilitas, empati, dan kemandirian pengguna. Bantuan yang jelas dan proporsional menyelesaikan kebutuhan tanpa mengabaikan antrean."
  },
  {
    id: "tkp-002", category: "TKP", topic: "Kerja Sama", subtopic: "Pembagian tugas tim", skills: ["kolaborasi","komunikasi","manajemen-tim"], difficulty: "Menengah",
    prompt: "Tim Anda mendapat tugas mendadak dengan tenggat singkat. Salah satu anggota tertinggal karena belum memahami pembagian tugas.",
    options: [
      { id: "A", text: "Menyelesaikan bagian sendiri dan mengabaikan anggota tersebut.", score: 1 },
      { id: "B", text: "Mengambil alih semua tugas agar cepat selesai.", score: 2 },
      { id: "C", text: "Menyampaikan kekurangannya kepada atasan tanpa berdiskusi.", score: 2 },
      { id: "D", text: "Mengajak tim menyamakan prioritas, membagi ulang pekerjaan secara adil, dan membantu seperlunya.", score: 5 },
      { id: "E", text: "Menunda pekerjaan sampai semua anggota siap.", score: 1 }
    ],
    explanation: "Kolaborasi efektif membutuhkan komunikasi, pembagian beban yang adil, dan fokus pada target bersama."
  },
  {
    id: "tkp-003", category: "TKP", topic: "Profesionalisme", subtopic: "Akurasi dan koreksi laporan", skills: ["profesionalisme","akurasi","akuntabilitas"], difficulty: "Sulit",
    prompt: "Anda menemukan kesalahan pada laporan yang sudah hampir dikirim, sementara atasan sedang tidak berada di kantor.",
    options: [
      { id: "A", text: "Mengirim laporan karena tenggat sudah dekat.", score: 1 },
      { id: "B", text: "Menghapus bagian yang salah tanpa memeriksa dampaknya.", score: 2 },
      { id: "C", text: "Memeriksa sumber data, memperbaiki sesuai kewenangan, dan mendokumentasikan perubahan sebelum mengirim.", score: 5 },
      { id: "D", text: "Menunggu atasan kembali meskipun tenggat terlewati.", score: 2 },
      { id: "E", text: "Meminta rekan mengirim laporan atas namanya.", score: 1 }
    ],
    explanation: "Profesionalisme berarti menjaga akurasi, bertindak sesuai kewenangan, dan mendokumentasikan koreksi. Jika koreksi melampaui kewenangan, eskalasikan melalui jalur yang tepat."
  },
  {
    id: "tkp-004", category: "TKP", topic: "Adaptasi", subtopic: "Adaptasi teknologi kerja", skills: ["adaptasi","literasi-digital","pembelajaran"], difficulty: "Mudah",
    prompt: "Instansi menerapkan aplikasi kerja baru. Anda belum terbiasa, sedangkan pekerjaan rutin tetap harus selesai.",
    options: [
      { id: "A", text: "Tetap menggunakan cara lama tanpa mempelajari aplikasi baru.", score: 1 },
      { id: "B", text: "Mempelajari panduan, mencoba fitur pada tugas berisiko rendah, dan meminta bantuan bila diperlukan.", score: 5 },
      { id: "C", text: "Menunggu rekan mengerjakan seluruh tugas melalui aplikasi.", score: 2 },
      { id: "D", text: "Mengeluhkan perubahan kepada semua anggota tim.", score: 1 },
      { id: "E", text: "Menggunakan aplikasi tanpa membaca prosedur.", score: 2 }
    ],
    explanation: "Kemampuan beradaptasi ditunjukkan dengan kemauan belajar, mencoba secara bertanggung jawab, dan meminta dukungan saat diperlukan."
  }
];

export const CATEGORY_LABELS: Record<ExamCategory, string> = {
  TWK: "Tes Wawasan Kebangsaan",
  TIU: "Tes Intelegensia Umum",
  TKP: "Tes Karakteristik Pribadi"
};
