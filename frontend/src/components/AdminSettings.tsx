"use client";

import { useEffect, useState, type FormEvent } from "react";
import { Phone, Lock, Save, Eye, EyeOff, RefreshCw, LoaderCircle } from "lucide-react";
import { api, clearAdminToken } from "@/lib/api";

type SettingsData = { email: string; whatsapp_number: string };
export default function AdminSettings({ onAccountChanged }: { onAccountChanged: () => void }) {
  const [data, setData] = useState<SettingsData | null>(null);
  const [number, setNumber] = useState("");
  const [email, setEmail] = useState("");
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [confirm, setConfirm] = useState("");
  const [show, setShow] = useState(false);
  const [busy, setBusy] = useState<"store" | "account" | "load" | null>("load");
  const [storeError, setStoreError] = useState("");
  const [accountError, setAccountError] = useState("");
  const [notice, setNotice] = useState("");
  const [loadError, setLoadError] = useState("");
  async function load() {
    setBusy("load"); setLoadError("");
    try {
      const result = await api<SettingsData>("/admin/settings");
      setData(result); setNumber(result.whatsapp_number); setEmail(result.email);
    } catch (e: any) { setLoadError(e.message || "Pengaturan gagal dimuat."); }
    finally { setBusy(null); }
  }
  useEffect(() => { void load(); }, []);
  async function saveStore(e: FormEvent) {
    e.preventDefault(); if (busy) return;
    setStoreError(""); setNotice(""); setBusy("store");
    try {
      const result = await api<SettingsData & { message: string }>("/admin/settings/store", {
        method: "PUT", body: JSON.stringify({ whatsapp_number: number.trim() })
      });
      setData(result); setNumber(result.whatsapp_number); setNotice(result.message);
    } catch (e: any) { setStoreError(e.message || "Nomor gagal disimpan."); }
    finally { setBusy(null); }
  }
  async function saveAccount(e: FormEvent) {
    e.preventDefault(); if (busy) return;
    setAccountError("");
    if (next !== confirm) { setAccountError("Konfirmasi password baru tidak sama."); return; }
    if (next && (next.length < 8 || new TextEncoder().encode(next).length > 72)) {
      setAccountError("Password baru minimal 8 karakter dan maksimal 72 byte."); return;
    }
    if (email.trim().toLowerCase() === data?.email && !next) {
      setAccountError("Belum ada perubahan akun."); return;
    }
    setBusy("account");
    try {
      await api("/admin/settings/account", { method: "PUT", body: JSON.stringify({
        email: email.trim(), current_password: current, new_password: next || null
      }) });
      setCurrent(""); setNext(""); setConfirm("");
      clearAdminToken();
      sessionStorage.setItem("mieoke_account_updated", "1");
      onAccountChanged();
    } catch (e: any) { setAccountError(e.message || "Akun gagal diperbarui."); }
    finally { setBusy(null); }
  }
  if (!data) return <div className="ops-content"><section className="ops-panel">
    {busy === "load" ? <p className="ops-inline-loading" role="status"><LoaderCircle className="ops-icon-spin" size={16}/> Memuat pengaturan...</p> : <><p role="alert">{loadError}</p><button className="ops-btn ops-btn-light" onClick={load}><RefreshCw size={15}/> Coba lagi</button></>}
  </section></div>;
  return <div className="ops-content ops-settings">
    <div className="ops-page-intro"><div><h2>Pengaturan toko dan akun</h2><p>Kelola kontak Mie Oke dan akses dashboard dari satu tempat.</p></div></div>
    <div className="ops-settings-grid">
      <section className="ops-panel ops-settings-panel">
        <div className="ops-settings-heading"><span className="ops-settings-icon"><Phone size={21}/></span><div><h3>WhatsApp Business</h3><p>Kontak untuk pelanggan</p></div></div>
        <form className="ops-settings-form" onSubmit={saveStore}>
          <div className="field"><label htmlFor="business-whatsapp">Nomor WhatsApp</label><input className="input" id="business-whatsapp" type="tel" autoComplete="tel" maxLength={40} value={number} onChange={e=>{setNumber(e.target.value);setNotice("");}} placeholder="08xxxxxxxxxx atau +628xxxxxxxxxx"/><p className="ops-settings-help">Nomor ini digunakan pada halaman tracking dan informasi kontak asisten AI. Kosongkan untuk menonaktifkan kontak WhatsApp pelanggan.</p></div>
          {storeError && <p className="ops-settings-error" role="alert">{storeError}</p>}
          {notice && <p className="ops-settings-success" role="status">{notice}</p>}
          <button className="ops-btn ops-btn-primary" type="submit" disabled={!!busy || number.trim() === data.whatsapp_number} aria-busy={busy==="store"}>{busy==="store"?<LoaderCircle className="ops-icon-spin" size={16}/>:<Save size={16} />}{busy === "store" ? "Menyimpan..." : "Simpan nomor WhatsApp"}</button>
        </form>
      </section>
      <section className="ops-panel ops-settings-panel">
        <div className="ops-settings-heading"><span className="ops-settings-icon"><Lock size={21}/></span><div><h3>Akun admin</h3><p>Perbarui email dan password login</p></div></div>
        <form className="ops-settings-form" onSubmit={saveAccount}>
          <div className="field"><label htmlFor="settings-email">Email admin</label><input className="input" id="settings-email" type="email" autoComplete="username" maxLength={255} required value={email} onChange={e=>setEmail(e.target.value)}/></div>
          <div className="field"><label htmlFor="settings-current">Password saat ini</label><input className="input" id="settings-current" type={show ? "text" : "password"} autoComplete="current-password" maxLength={256} required value={current} onChange={e=>setCurrent(e.target.value)}/></div>
          <div className="field"><label htmlFor="settings-new">Password baru (opsional)</label><input className="input" id="settings-new" type={show ? "text" : "password"} autoComplete="new-password" maxLength={72} value={next} onChange={e=>setNext(e.target.value)} placeholder="Minimal 8 karakter"/><p className="ops-settings-help">Kosongkan jika hanya ingin mengubah email.</p></div>
          <div className="field"><label htmlFor="settings-confirm">Konfirmasi password baru</label><input className="input" id="settings-confirm" type={show ? "text" : "password"} autoComplete="new-password" maxLength={72} value={confirm} required={!!next} onChange={e=>setConfirm(e.target.value)}/></div>
          <button type="button" className="ops-text-btn ops-show-password" onClick={()=>setShow(v=>!v)}>{show ? <EyeOff size={17}/> : <Eye size={17}/>} {show ? "Sembunyikan password" : "Tampilkan password"}</button>
          <p className="ops-settings-help">Demi keamanan, semua sesi lama berakhir setelah kredensial diubah. Masuk kembali menggunakan email dan password terbaru.</p>
          {accountError && <p className="ops-settings-error" role="alert">{accountError}</p>}
          <button className="ops-btn ops-btn-primary" type="submit" disabled={!!busy} aria-busy={busy==="account"}>{busy==="account"?<LoaderCircle className="ops-icon-spin" size={16}/>:<Save size={16} />}{busy === "account" ? "Menyimpan..." : "Perbarui akun"}</button>
        </form>
      </section>
    </div>
    <button className="ops-btn ops-btn-light ops-settings-logout" type="button" onClick={()=>{clearAdminToken();onAccountChanged();}}>Keluar dari akun</button>
  </div>;
}
