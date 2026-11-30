"use client";

import Link from "next/link";
import { useParams, useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { ArrowRight, Clock3, Download, ShieldAlert, UploadCloud } from "lucide-react";
import ShopShell from "@/components/ShopShell";
import { api, formatDateTimeWIB, OrderPublic, rupiah, saveOrderRef } from "@/lib/api";

function paymentStatusLabel(status: string) {
  if (status === "under_review") return "Menunggu Verifikasi";
  if (status === "rejected") return "Bukti Ditolak";
  if (status === "paid") return "Lunas";
  return "Menunggu Pembayaran";
}

export default function BayarQrisPage() {
  const { token } = useParams<{ token: string }>();
  const router = useRouter();
  const fileInput = useRef<HTMLInputElement>(null);
  const [order, setOrder] = useState<OrderPublic | null>(null);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [proofFile, setProofFile] = useState<File | null>(null);
  const [err, setErr] = useState("");

  async function loadData() {
    try {
      const currentOrder = await api<OrderPublic>(`/orders/track/${token}`);
      setOrder(currentOrder);
      saveOrderRef({
        token,
        order_number: currentOrder.order_number,
        created_at: currentOrder.created_at || new Date().toISOString(),
      });
      if (currentOrder.payment_status === "paid" || currentOrder.status !== "awaiting_payment") {
        router.replace(`/track/${token}`);
      }
    } catch (e: any) {
      setErr(e.message || "Data pembayaran tidak ditemukan.");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadData();
    const timer = setInterval(loadData, 6000);
    return () => clearInterval(timer);
  }, [token]);

  async function handleSubmitProof() {
    if (!proofFile) {
      setErr("Pilih screenshot bukti pembayaran terlebih dahulu.");
      return;
    }
    if (proofFile.size > 4 * 1024 * 1024) {
      setErr("Ukuran bukti pembayaran maksimal 4 MB.");
      return;
    }
    if (!["image/jpeg", "image/png", "image/webp"].includes(proofFile.type)) {
      setErr("Pilih gambar berformat JPG, PNG, atau WebP.");
      return;
    }

    setBusy(true);
    setErr("");
    try {
      const formData = new FormData();
      formData.append("file", proofFile);
      await api(`/payments/qris/proof/${token}`, { method: "POST", body: formData });
      setProofFile(null);
      if (fileInput.current) fileInput.current.value = "";
      await loadData();
    } catch (e: any) {
      setErr(e.message || "Bukti pembayaran gagal dikirim.");
    } finally {
      setBusy(false);
    }
  }

  const canUpload = order?.payment_status === "pending" || order?.payment_status === "rejected";

  return (
    <ShopShell hideStickyCart>
      <main className="container" style={{ maxWidth: 620, paddingTop: 28, paddingBottom: 48 }}>
        {loading ? (
          <div className="card card-pad stack gap-12">
            <div className="skeleton" style={{ height: 28, width: "60%" }} />
            <div className="skeleton" style={{ height: 220, width: "100%" }} />
          </div>
        ) : err && !order ? (
          <div className="card card-pad stack gap-12">
            <div className="alert alert-error">{err}</div>
            <Link href="/" className="btn btn-outline">
              Kembali ke Menu
            </Link>
          </div>
        ) : order ? (
          <div className="stack gap-16">
            <div className="receipt stack gap-16">
              <div className="row between wrap gap-8">
                <div>
                  <span className="eyebrow">Pembayaran QRIS Mie Oke</span>
                  <h1 className="num" style={{ fontSize: 24, marginTop: 4 }}>
                    {order.order_number}
                  </h1>
                </div>
                <span className={`badge ${order.payment_status === "rejected" ? "badge-chili" : order.payment_status === "under_review" ? "badge-sky" : "badge-yolk"} badge-dot`}>
                  {paymentStatusLabel(order.payment_status)}
                </span>
              </div>

              <section className="card card-pad stack gap-12" style={{ background: "var(--paper)", textAlign: "center" }}>
                <div className="small muted">Total yang harus dibayar</div>
                <div
                  className="num"
                  style={{
                    fontFamily: "var(--font-display)",
                    fontSize: 36,
                    fontWeight: 800,
                    color: "var(--chili)",
                  }}
                >
                  {rupiah(order.total)}
                </div>

                <img
                  src="/qris-mie-oke.jpeg"
                  alt="QRIS resmi MIE OKE RAJAWALI"
                  style={{
                    display: "block",
                    width: "min(100%, 340px)",
                    height: "auto",
                    margin: "4px auto",
                    border: "1px solid var(--line)",
                    borderRadius: 12,
                  }}
                />
                <a href="/qris-mie-oke.jpeg" download="QRIS-Mie-Oke.jpeg" className="btn btn-outline" style={{ width: "fit-content", margin: "0 auto" }}>
                  <Download size={16} />
                  <span>Unduh QRIS</span>
                </a>
                <p className="small muted" style={{ maxWidth: "42ch", margin: "0 auto" }}>
                  Pastikan nama merchant <strong>MIE OKE RAJAWALI</strong>, lalu masukkan nominal persis seperti total pesanan.
                </p>
              </section>

              <section className="stack gap-8">
                <h2 style={{ fontSize: 18 }}>Petunjuk Pembayaran</h2>
                <ol className="small muted" style={{ paddingLeft: 22, lineHeight: 1.8, margin: 0 }}>
                  <li>Buka aplikasi mobile banking atau e-wallet dan pilih menu Scan QRIS.</li>
                  <li>Pindai QRIS Mie Oke. Jika memakai HP yang sama, unduh QRIS dan gunakan fitur scan dari galeri atau perangkat lain.</li>
                  <li>Pastikan nama merchant adalah <strong>MIE OKE RAJAWALI</strong> dan nominal sesuai total pesanan.</li>
                  <li>Selesaikan transaksi, lalu simpan screenshot bukti pembayaran yang berhasil.</li>
                </ol>
              </section>
            </div>

            {order.payment_status === "under_review" && (
              <section className="card card-pad stack gap-12">
                <div className="alert alert-info">
                  <Clock3 size={18} style={{ flex: "none", marginTop: 2 }} />
                  <div className="small">
                    Bukti pembayaran sudah diterima dan sedang diperiksa admin. Pesanan belum diproses sampai pembayaran terverifikasi.
                    {order.payment_proof?.uploaded_at && (
                      <span className="block" style={{ marginTop: 5 }}>
                        Dikirim {formatDateTimeWIB(order.payment_proof.uploaded_at)}
                      </span>
                    )}
                  </div>
                </div>
              </section>
            )}

            {order.payment_status === "rejected" && (
              <div className="alert alert-error">
                <ShieldAlert size={18} style={{ flex: "none", marginTop: 2 }} />
                <div className="small">
                  <strong>Bukti pembayaran perlu diperbaiki.</strong>{" "}
                  {order.payment_proof?.rejection_reason || "Hubungi admin untuk mengetahui alasannya."} Silakan unggah bukti yang benar.
                </div>
              </div>
            )}

            {err && <div className="alert alert-error">{err}</div>}

            {canUpload && (
              <section className="card card-pad stack gap-12">
                <div>
                  <h2 style={{ fontSize: 18 }}>Upload Bukti Pembayaran</h2>
                  <p className="small muted" style={{ marginTop: 5 }}>
                    Pastikan screenshot menampilkan nominal, nama merchant, dan transaksi berhasil. Bukti akan diperiksa admin secara manual.
                  </p>
                </div>
                <label className="field">
                  <span className="small strong">Pilih gambar bukti pembayaran</span>
                  <input
                    ref={fileInput}
                    className="input"
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    onChange={(event) => {
                      setProofFile(event.target.files?.[0] || null);
                      setErr("");
                    }}
                  />
                  <span className="hint">JPG, PNG, atau WebP. Maksimal 4 MB.</span>
                </label>
                {proofFile && <div className="small muted">{proofFile.name}</div>}
                <button
                  type="button"
                  className="btn btn-primary btn-lg btn-block"
                  onClick={handleSubmitProof}
                  disabled={busy || !proofFile}
                >
                  {busy ? <Clock3 size={18} /> : <UploadCloud size={18} />}
                  <span>{busy ? "Mengirim bukti..." : "Kirim Bukti Pembayaran"}</span>
                </button>
                <p className="tiny muted" style={{ margin: 0 }}>
                  Screenshot bukan bukti final bahwa dana sudah diterima. Admin akan mencocokkan pembayaran dengan riwayat transaksi merchant.
                </p>
              </section>
            )}

            <div className="row between wrap gap-8">
              <Link href={`/track/${token}`} className="btn btn-outline">
                <span>Buka Halaman Status Pesanan</span>
                <ArrowRight size={15} />
              </Link>
              <Link href="/" className="small muted">
                Kembali ke Beranda
              </Link>
            </div>
          </div>
        ) : null}
      </main>
    </ShopShell>
  );
}
