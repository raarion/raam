#!/usr/bin/env python3
"""Bangun situs statis (EN + ID) dari satu sumber. Jalankan: python3 tools/build_site.py"""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BASE = "https://raarion.github.io/raam/"
REPO = "https://github.com/raarion/raam"
VERSION = re.search(r'"(.+)"', (ROOT / "raam/__init__.py").read_text()).group(1)
INSTALL = "curl -fsSL https://raw.githubusercontent.com/raarion/raam/main/install-raam.sh | bash"
UPDATED = "2026-12-29"


def T(en, idn):
    return {"en": en, "id": idn}


def page_name(stem, lang):
    return f"{stem}.html" if lang == "en" else f"{stem}-id.html" if stem != "index" else "id.html"


def url(stem, lang):
    name = page_name(stem, lang)
    return BASE if name == "index.html" else BASE + name


def shell(stem, lang, title, desc, body, extra_head=""):
    t = lambda pair: pair[lang]
    other = "id" if lang == "en" else "en"
    home = page_name("index", lang)
    links = "".join(f'<li><a href="{home}#{anchor}">{t(label)}</a></li>' for anchor, label in (
        ("features", T("Features", "Fitur")), ("drafts", T("Drafts", "Draft")),
        ("install", T("Install", "Pasang")), ("faq", T("FAQ", "Tanya jawab"))))
    return f'''<!DOCTYPE html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="{url(stem, lang)}">
<link rel="alternate" hreflang="en" href="{url(stem, "en")}">
<link rel="alternate" hreflang="id" href="{url(stem, "id")}">
<link rel="alternate" hreflang="x-default" href="{url(stem, "en")}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="RAAM">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{desc}">
<meta property="og:url" content="{url(stem, lang)}">
<meta property="og:image" content="{BASE}assets/og-image.png">
<meta property="og:image:width" content="1200">
<meta property="og:image:height" content="630">
<meta property="og:locale" content="{"en_US" if lang == "en" else "id_ID"}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#14060a">
<link rel="icon" type="image/svg+xml" href="assets/logo-raam.svg">
<link rel="apple-touch-icon" href="assets/logo-raam.png">
<link rel="preload" href="assets/fonts/plus-jakarta-sans-latin-800-normal.woff2" as="font" type="font/woff2" crossorigin>
<link rel="stylesheet" href="styles.css">
{extra_head}</head>
<body>
<a class="skip" href="#main">{t(T("Skip to content", "Lompat ke isi"))}</a>
<header class="nav">
  <div class="wrap nav__in">
    <a class="brand" href="{home}"><img src="assets/logo-raam.svg" alt="" width="34" height="34"><b>RAAM</b></a>
    <button class="nav__toggle" type="button" aria-expanded="false" aria-controls="menu">Menu</button>
    <ul class="nav__links" id="menu">{links}
      <li><a class="lang" href="{page_name(stem, other)}" hreflang="{other}" lang="{other}">{"Bahasa Indonesia" if other == "id" else "English"}</a></li>
      <li><a class="btn btn--small" href="{REPO}">GitHub</a></li>
    </ul>
  </div>
</header>
<main id="main">
{body}
</main>
<footer class="foot">
  <div class="wrap foot__in">
    <p class="brand"><img src="assets/logo-raam.svg" alt="" width="28" height="28"><b>RAAM</b> <span>One room. Every storage.</span></p>
    <p><a href="{page_name("privacy", lang)}">{t(T("Privacy", "Privasi"))}</a> <a href="{page_name("terms", lang)}">{t(T("Terms", "Ketentuan"))}</a> <a href="{REPO}/blob/main/CHANGELOG.md">{t(T("Changelog", "Catatan rilis"))}</a> <a href="{REPO}/issues">{t(T("Report a problem", "Laporkan masalah"))}</a></p>
    <p class="muted">© 2026 RAAM contributors. GPL-3.0.</p>
  </div>
</footer>
<script src="script.js" defer></script>
</body>
</html>
'''


def index(lang):
    t = lambda pair: pair[lang]
    shots = [("dashboard-dark", T("Dashboard", "Dashboard")), ("dashboard-light", T("Light theme", "Tema terang")),
             ("github-dark", T("GitHub online", "GitHub online")), ("files-light", T("File manager", "Pengelola file"))]
    tabs = "".join(f'<button type="button" data-shot="assets/screens/{n}.webp" aria-pressed="{str(i == 0).lower()}">{t(l)}</button>'
                   for i, (n, l) in enumerate(shots))
    rooms = [("local", T("Your computer", "Komputermu"),
              T("A full file manager: preview, edit text, Trash, archives, bookmarks, drag and drop.",
                "Pengelola file lengkap: pratinjau, edit teks, Trash, arsip, bookmark, seret dan lepas.")),
             ("github", T("GitHub", "GitHub"),
              T("Browse without cloning. Edit, rename, upload, then send everything as one commit. Keep an offline copy only when you want one.",
                "Jelajah tanpa clone. Edit, ganti nama, unggah, lalu kirim semuanya sebagai satu commit. Salinan offline hanya kalau kamu mau.")),
             ("drive", T("Google Drive", "Google Drive"),
              T("Browse through your own rclone remote. Changes wait as drafts, and deletions go to Drive’s Bin.",
                "Jelajah lewat remote rclone milikmu. Perubahan menunggu sebagai draft, dan yang dihapus masuk Sampah Drive."))]
    cards = "".join(f'<article class="room room--{k}"><span class="dot"></span><h3>{t(h)}</h3><p>{t(p)}</p></article>' for k, h, p in rooms)
    steps = [(T("Edit", "Edit"), T("Change a file as if it lived on your disk. RAAM keeps a temporary copy, not a pile of downloads.",
                                   "Ubah file seolah ada di komputermu. RAAM menyimpan salinan sementara, bukan tumpukan unduhan."),
              T("README.md changed", "README.md diubah")),
             (T("Review", "Tinjau"), T("See every pending change in one list and throw away what you don’t want.",
                                       "Lihat semua perubahan yang menunggu dalam satu daftar, dan buang yang tidak jadi."),
              T("2 changes waiting", "2 perubahan menunggu")),
             (T("Send", "Kirim"), T("Nothing on the server changes until you press Send. If the file changed there meanwhile, RAAM does not silently overwrite it.",
                                    "Tidak ada yang berubah di server sampai kamu menekan Kirim. Kalau file di sana sudah berubah, RAAM tidak menimpanya diam-diam."),
              T("Sent as one commit", "Terkirim sebagai satu commit"))]
    step_html = "".join(f'<li><button type="button" class="step" data-state="{t(s)}" aria-pressed="{str(i == 0).lower()}"><b>{t(h)}</b><span>{t(p)}</span></button></li>'
                        for i, (h, p, s) in enumerate(steps))
    features = [
        (T("Copy and move anywhere", "Salin dan pindah ke mana saja"), T("Between your computer, GitHub and Drive. A move deletes the source only after the destination is verified.", "Antara komputer, GitHub, dan Drive. Saat memindahkan, sumber baru dihapus setelah tujuan terbukti utuh.")),
        (T("Large files", "File besar"), T("Up to 5 GB per file to Drive, with progress and cancel. GitHub’s own limit of 100 MiB per repository file applies.", "Sampai 5 GB per file ke Drive, dengan progres dan tombol batal. Batas GitHub 100 MiB per file repo tetap berlaku.")),
        (T("Your disk stays clean", "Disk tetap lega"), T("Previews live in a size-limited cache. Offline copies are listed with their size and what you would lose by deleting them.", "Pratinjau tinggal di cache yang dibatasi. Salinan offline ditampilkan beserta ukuran dan apa yang hilang kalau dihapus.")),
        (T("Plugins", "Plugin"), T("Switch features off, or add your own from a single Python file.", "Matikan fitur, atau tambahkan milikmu dari satu file Python.")),
        (T("Light and dark", "Terang dan gelap"), T("A burgundy theme of its own, with a dashboard that shows what is waiting to be sent.", "Tema burgundy tersendiri, dengan dashboard yang menunjukkan apa yang menunggu dikirim.")),
        (T("No RAAM account", "Tanpa akun RAAM"), T("No server of ours, no analytics. Your computer talks directly to the services you connect.", "Tanpa server kami, tanpa analitik. Komputermu berbicara langsung dengan layanan yang kamu hubungkan.")),
    ]
    feat_html = "".join(f"<div><h3>{t(h)}</h3><p>{t(p)}</p></div>" for h, p in features)
    faq = [
        (T("Which systems does RAAM run on?", "RAAM berjalan di sistem apa?"), T("Linux with Python 3.10+ and GTK 3. It is developed on Linux Mint. Windows and macOS are not supported.", "Linux dengan Python 3.10+ dan GTK 3. Dikembangkan di Linux Mint. Windows dan macOS belum didukung.")),
        (T("What language is the app in?", "Aplikasinya berbahasa apa?"), T("English and Indonesian. RAAM follows your system language, and you can change it in the View menu.", "Indonesia dan Inggris. RAAM mengikuti bahasa sistem, dan bisa diganti di menu Tampilan.")),
        (T("Is it free?", "Apakah gratis?"), T("Yes. RAAM is open source under GPL-3.0.", "Ya. RAAM bersumber terbuka dengan lisensi GPL-3.0.")),
        (T("How do I connect GitHub and Drive?", "Bagaimana menghubungkan GitHub dan Drive?"), T("GitHub uses a personal access token that you create. Drive uses rclone with your own Google client ID.", "GitHub memakai personal access token yang kamu buat. Drive memakai rclone dengan client ID Google milikmu.")),
        (T("Is it safe to move files?", "Amankah memindahkan file?"), T("RAAM verifies the destination before touching the source. It is still young software, so keep backups.", "RAAM memeriksa tujuan sebelum menyentuh sumber. Meski begitu, ini perangkat lunak muda, jadi tetap simpan cadangan.")),
    ]
    faq_html = "".join(f"<details><summary>{t(q)}</summary><p>{t(a)}</p></details>" for q, a in faq)
    ld = [{"@context": "https://schema.org", "@type": "SoftwareApplication", "name": "RAAM",
           "applicationCategory": "UtilitiesApplication", "operatingSystem": "Linux", "softwareVersion": VERSION,
           "url": url("index", lang), "downloadUrl": REPO, "license": "https://www.gnu.org/licenses/gpl-3.0.html",
           "image": BASE + "assets/og-image.png", "offers": {"@type": "Offer", "price": "0", "priceCurrency": "USD"}},
          {"@context": "https://schema.org", "@type": "FAQPage", "mainEntity": [
              {"@type": "Question", "name": t(q), "acceptedAnswer": {"@type": "Answer", "text": t(a)}} for q, a in faq]}]
    body = f'''
<section class="hero">
  <div class="wrap">
    <h1>One room.<br>Every storage.</h1>
    <p class="lead">{t(T("RAAM is a Linux file manager where your computer, GitHub and Google Drive sit in the same window, and nothing is sent until you say so.",
                        "RAAM adalah pengelola file Linux yang menyatukan komputermu, GitHub, dan Google Drive dalam satu jendela, dan tidak mengirim apa pun sebelum kamu setuju."))}</p>
    <p class="actions"><a class="btn" href="#install">{t(T("Install RAAM", "Pasang RAAM"))}</a><a class="btn btn--ghost" href="{REPO}">{t(T("Read the source", "Lihat kode sumber"))}</a></p>
    <p class="muted">{t(T("Version", "Versi"))} {VERSION}, Linux, GPL-3.0</p>
    <svg class="wires" viewBox="0 0 900 120" aria-hidden="true" preserveAspectRatio="none">
      <path class="w-local" d="M90 0C90 80 450 40 450 120"/><path class="w-github" d="M450 0V120"/><path class="w-drive" d="M810 0C810 80 450 40 450 120"/>
    </svg>
    <div class="stage" data-tilt>
      <figure class="window"><img id="shot" src="assets/screens/dashboard-dark.webp" width="1280" height="800" fetchpriority="high"
        alt="{t(T("RAAM showing storage cards and pending drafts", "RAAM menampilkan kartu penyimpanan dan draft yang menunggu"))}"></figure>
    </div>
    <div class="tabs" role="group" aria-label="{t(T("Choose a screenshot", "Pilih tangkapan layar"))}">{tabs}</div>
    <p class="muted center">{t(T("Real screenshots of the app with sample data.", "Tangkapan layar asli aplikasi dengan data contoh."))}</p>
  </div>
</section>

<section class="band" id="features">
  <div class="wrap">
    <h2>{t(T("Three rooms, one door", "Tiga ruang, satu pintu"))}</h2>
    <div class="rooms">{cards}</div>
    <div class="grid">{feat_html}</div>
  </div>
</section>

<section class="band band--wine" id="drafts">
  <div class="wrap split">
    <div>
      <h2>{t(T("Your changes wait for you", "Perubahanmu menunggu kamu"))}</h2>
      <ol class="steps">{step_html}</ol>
    </div>
    <div class="ticket" aria-live="polite">
      <p><span class="dot dot--github"></span> raarion/raam</p>
      <ul><li>README.md</li><li>docs/roadmap.md</li></ul>
      <p class="ticket__state" id="state">{t(steps[0][2])}</p>
    </div>
  </div>
</section>

<section class="band" id="install">
  <div class="wrap narrow">
    <h2>{t(T("Install it", "Pasang"))}</h2>
    <div class="cmd"><code id="cmd">{INSTALL}</code><button type="button" id="copy" data-done="{t(T("Copied", "Tersalin"))}">{t(T("Copy", "Salin"))}</button></div>
    <p>{t(T("The installer asks before adding system packages. You can", "Installer bertanya dulu sebelum memasang paket sistem. Kamu bisa"))} <a href="{REPO}/blob/main/install-raam.sh">{t(T("read it first", "membacanya dulu"))}</a>. {t(T("For Drive you also need rclone.", "Untuk Drive kamu juga butuh rclone."))}</p>
    <h3 id="terminal">{t(T("Optional: a terminal panel", "Opsional: panel terminal"))}</h3>
    <p>{t(T("A plugin that puts a real terminal at the bottom of the window. It follows the local folder you open.", "Plugin yang menaruh terminal sungguhan di bawah jendela. Terminalnya mengikuti folder lokal yang kamu buka."))}</p>
    <ol>
      <li><code>sudo apt install gir1.2-vte-2.91</code></li>
      <li><a href="https://raw.githubusercontent.com/raarion/raam/main/contrib/terminal_panel.py" download>{t(T("Download terminal_panel.py", "Unduh terminal_panel.py"))}</a></li>
      <li>{t(T("In RAAM: Tools → Manage plugins → Install from file.", "Di RAAM: Alat → Kelola plugin → Pasang dari file."))}</li>
      <li>{t(T("Reopen RAAM and press Ctrl+Shift+F12.", "Buka ulang RAAM, lalu tekan Ctrl+Shift+F12."))}</li>
    </ol>
    <p>{t(T("A plugin runs with your account’s permissions. Install only files you trust.", "Plugin berjalan dengan hak akunmu. Pasang hanya file yang kamu percaya."))} <a href="{REPO}/blob/main/docs/PLUGIN-TERMINAL.md">{t(T("Full guide", "Panduan lengkap"))}</a></p>
  </div>
</section>

<section class="band" id="faq">
  <div class="wrap narrow"><h2>{t(T("Questions", "Pertanyaan"))}</h2>{faq_html}</div>
</section>'''
    title = t(T("RAAM: Linux file manager for local files, GitHub and Google Drive",
                "RAAM: pengelola file Linux untuk komputer, GitHub, dan Google Drive"))
    desc = t(T("Free, open-source Linux file manager that unites your disk, GitHub and Google Drive, with drafts you review before sending.",
               "Pengelola file Linux gratis dan sumber terbuka yang menyatukan disk, GitHub, dan Google Drive, dengan draft yang kamu tinjau dulu."))
    head = f'<script type="application/ld+json">{json.dumps(ld, ensure_ascii=False)}</script>\n'
    return shell("index", lang, title, desc, body, head)


PRIVACY = [
    (T("What RAAM accesses", "Data yang diakses RAAM"), T(
        "<p>RAAM reads the files and folders you open. For GitHub it uses GitHub’s REST API and <code>git</code> with a personal access token you provide; the token is kept in your system keyring, or only in memory if no keyring is available. For Google Drive it uses your <code>rclone</code> remote; Drive credentials stay in rclone’s own configuration.</p>",
        "<p>RAAM membaca file dan folder yang kamu buka. Untuk GitHub, RAAM memakai REST API GitHub dan <code>git</code> dengan personal access token dari kamu; token disimpan di keyring sistem, atau hanya di memori jika keyring tidak ada. Untuk Google Drive, RAAM memakai remote <code>rclone</code> milikmu; kredensial Drive tetap di konfigurasi rclone.</p>")),
    (T("What stays on your device", "Data yang tersimpan di perangkatmu"), T(
        "<ul><li>A size-limited cache of files you preview (<code>~/.cache/raam/</code>).</li><li>Unsent drafts, including file contents, and a short list of recently opened paths (<code>~/.local/share/raam-data/</code>). Drafts remain until you send or discard them.</li><li>Offline repository copies you choose to make (<code>~/RAAM/github/</code>).</li></ul>",
        "<ul><li>Cache berbatas berisi file yang kamu pratinjau (<code>~/.cache/raam/</code>).</li><li>Draft yang belum dikirim, termasuk isi filenya, dan daftar singkat path yang terakhir dibuka (<code>~/.local/share/raam-data/</code>). Draft tetap ada sampai kamu kirim atau buang.</li><li>Salinan offline repo yang kamu pilih untuk disimpan (<code>~/RAAM/github/</code>).</li></ul>")),
    (T("What we do not collect", "Yang tidak kami kumpulkan"), T(
        "<p>We run no server that receives your files or credentials, and the app has no analytics or automatic crash reports. We do not sell or share data.</p>",
        "<p>Kami tidak menjalankan server yang menerima file atau kredensialmu, dan aplikasi ini tanpa analitik maupun laporan crash otomatis. Kami tidak menjual atau membagikan data.</p>")),
    (T("This website", "Situs ini"), T(
        "<p>This is a static site without cookies, analytics or third-party fonts. The hosting provider may keep basic server logs, such as IP address and requested page.</p>",
        "<p>Ini situs statis tanpa cookie, analitik, atau font pihak ketiga. Penyedia hosting mungkin menyimpan log server dasar, seperti alamat IP dan halaman yang diminta.</p>")),
    (T("Services you connect", "Layanan yang kamu hubungkan"), T(
        "<p>GitHub and Google handle the data they hold under their own privacy policies.</p>",
        "<p>GitHub dan Google mengelola data yang mereka simpan menurut kebijakan privasi masing-masing.</p>")),
    (T("Children, changes and contact", "Anak-anak, perubahan, dan kontak"), T(
        f'<p>RAAM is not directed at children under 13. Changes to this policy are shown by the date above. Questions: <a href="{REPO}/issues">open an issue</a>.</p>',
        f'<p>RAAM tidak ditujukan untuk anak di bawah 13 tahun. Perubahan kebijakan ditandai dengan tanggal di atas. Pertanyaan: <a href="{REPO}/issues">buka issue</a>.</p>')),
]

TERMS = [
    (T("Acceptance", "Persetujuan"), T("<p>By downloading, installing or using RAAM you agree to these terms. If you do not agree, do not use the app or this website.</p>",
                                       "<p>Dengan mengunduh, memasang, atau memakai RAAM, kamu menyetujui ketentuan ini. Jika tidak setuju, jangan memakai aplikasi atau situs ini.</p>")),
    (T("License", "Lisensi"), T("<p>RAAM is distributed under the license in its repository (GPL-3.0). Where these terms conflict with that license, the license governs the software.</p>",
                                "<p>RAAM didistribusikan dengan lisensi di repositorinya (GPL-3.0). Jika ketentuan ini bertentangan dengan lisensi, lisensilah yang berlaku untuk perangkat lunaknya.</p>")),
    (T("Acceptable use", "Penggunaan yang wajar"), T("<p>Do not use RAAM to break the law or infringe others’ rights, distribute malware or content you have no right to access, circumvent access controls, or interfere with others’ systems.</p>",
                                                     "<p>Jangan memakai RAAM untuk melanggar hukum atau hak orang lain, menyebarkan malware atau konten yang tidak berhak kamu akses, mengakali kontrol akses, atau mengganggu sistem orang lain.</p>")),
    (T("Third-party services", "Layanan pihak ketiga"), T("<p>You configure and authorize the GitHub tokens and rclone remotes yourself, and you are responsible for following those providers’ terms. RAAM is not an intermediary for their services.</p>",
                                                         "<p>Kamu sendiri yang menyiapkan dan memberi izin token GitHub serta remote rclone, dan bertanggung jawab mematuhi ketentuan penyedianya. RAAM bukan perantara layanan mereka.</p>")),
    (T("No warranty", "Tanpa jaminan"), T("<p>RAAM is provided <strong>as is</strong>, without any express or implied warranty, including merchantability, fitness for a particular purpose and non-infringement. It may contain bugs, and moving or deleting files can be destructive. <strong>Keep backups.</strong> We are not responsible for data loss.</p>",
                                          "<p>RAAM disediakan <strong>apa adanya</strong>, tanpa jaminan tersurat maupun tersirat, termasuk kelayakan jual, kesesuaian untuk tujuan tertentu, dan bebas pelanggaran. Mungkin ada bug, dan memindahkan atau menghapus file bisa merusak data. <strong>Simpan cadangan.</strong> Kami tidak bertanggung jawab atas kehilangan data.</p>")),
    (T("Limitation of liability", "Batasan tanggung jawab"), T("<p>To the maximum extent permitted by law, the authors and contributors are not liable for any direct, indirect, incidental, special or consequential damages arising from use of the software or this website.</p>",
                                                               "<p>Sejauh diizinkan hukum, penulis dan kontributor tidak bertanggung jawab atas kerugian langsung, tidak langsung, insidental, khusus, atau konsekuensial akibat pemakaian perangkat lunak atau situs ini.</p>")),
    (T("Changes and contact", "Perubahan dan kontak"), T(f'<p>The software and these terms may change; continued use means you accept the changes. Questions: <a href="{REPO}/issues">open an issue</a>.</p>',
                                                         f'<p>Perangkat lunak dan ketentuan ini dapat berubah; terus memakainya berarti menerima perubahan. Pertanyaan: <a href="{REPO}/issues">buka issue</a>.</p>')),
]


def legal(stem, lang, heading, sections):
    body = f'<article class="band legal"><div class="wrap narrow"><h1>{heading[lang]}</h1><p class="muted">{"Last updated" if lang == "en" else "Terakhir diperbarui"}: {UPDATED}</p>'
    body += "".join(f"<h2>{h[lang]}</h2>{p[lang]}" for h, p in sections) + "</div></article>"
    return shell(stem, lang, f"{heading[lang]}, RAAM", f"{heading[lang]} RAAM.", body)


def main():
    pages = []
    for lang in ("en", "id"):
        for stem, html in (("index", index(lang)),
                           ("privacy", legal("privacy", lang, T("Privacy Policy", "Kebijakan Privasi"), PRIVACY)),
                           ("terms", legal("terms", lang, T("Terms of Service", "Ketentuan Layanan"), TERMS))):
            (ROOT / page_name(stem, lang)).write_text(html)
            pages.append((stem, lang))
    entries = "".join(
        f'<url><loc>{url(s, l)}</loc><lastmod>{UPDATED}</lastmod>' +
        "".join(f'<xhtml:link rel="alternate" hreflang="{x}" href="{url(s, x)}"/>' for x in ("en", "id")) + "</url>\n"
        for s, l in pages)
    (ROOT / "sitemap.xml").write_text('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9" xmlns:xhtml="http://www.w3.org/1999/xhtml">\n' + entries + "</urlset>\n")
    (ROOT / "robots.txt").write_text(f"User-agent: *\nAllow: /\nSitemap: {BASE}sitemap.xml\n")


if __name__ == "__main__":
    main()
