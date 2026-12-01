# Görev Yöneticisi ve Kara Kutu: Uygulama Planı

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Sunucu yavaşlamalarını suçlusuyla birlikte 30 gün kaydeden "kara kutu" ve canlı, korumalı bir Görev Yöneticisi sayfası eklemek.

**Architecture:** Saf (G/Ç'siz, yalnız stdlib) mantık `server/procparse.py` içinde: `/proc` ayrıştırıcıları, cgroup gruplama, olay algılayıcı, teşhis metni, JSONL deposu, bellek halkası. `server/procs.py` bunları kullanan G/Ç katmanı: 5 sn'lik toplayıcı döngü + aiohttp uçları, `register(app, core)` deseniyle `app.py`'ye bağlanır. Arayüz: yeni `web/pages4.js` (Görevler sayfası) + Genel Bakış'ta bant/olay şeridi.

**Tech Stack:** Python 3.10+ stdlib, aiohttp (yalnız `procs.py`), derlemesiz vanilla JS. Testler `unittest` (pytest gerekmez), Windows geliştirme makinesinde de çalışır.

**Spec:** `docs/superpowers/specs/2026-11-30-gorev-yoneticisi-design.md`

## Global Constraints

- Yeni bağımlılık yok. `procparse.py` yalnız stdlib import eder (aiohttp, `features`, `pwd`, `fcntl` yok) ki testler Windows'ta koşsun.
- Örnekleme aralığı 5 sn; tur süresi 250 ms'yi aşarsa aralık 10 sn'ye çıkar ve günlüğe bir kez yazılır.
- Diske yazım yalnız saat başı (`hourly.jsonl`) ve olay kapanınca (`events.jsonl`). Klasör `core.DATA / "blackbox"` (0700), dosyalar 0600. Saklama 30 gün, günde bir budama, atomik `tmp → replace`.
- Kara kutu klasörü yedek listesine (`features.items_to_backup`) eklenmez.
- Olay eşikleri (sabit, tek yerde `procparse.THRESHOLDS`): başlama 2 dk sürekli, kapanma 1 dk sürekli; CPU ≥85 (veya PSI cpu ≥40) / kapanış <70; Disk iowait ≥25 (veya PSI io ≥30) / kapanış <15; Bellek kullanılabilir <%8 veya swap-in >1 MB/sn; Sıcaklık ≥ `temp_bad` / kapanış < `temp_warn`. Aynı tür 5 dk içinde tekrar başlarsa birleşir.
- Sonlandırma: `F.reauth` ile parola, `core.audit(request, "islem.sonlandir", ...)`, `starttime` eşleşmesi, korumalı liste, başka kullanıcının işlemi için `sudo -n kill`.
- Tüm yeni arayüz metinleri Türkçe kaynak + `EN` sözlüğüne İngilizce karşılık (`web/i18n4.js` sonuna).
- Yenileme: canlı liste 3 sn, yalnız sekme görünürken (mevcut `every`).

## Review Focus

1. **PID yeniden kullanımı / işlem tur arasında ölür:** `/proc/<pid>` okunurken dosya kaybolursa tur hatasız devam etmeli, o işlem atlanmalı (Task 4 testi: `test_sample_tolerates_vanished_pid`).
2. **comm içinde boşluk ve parantez** (`(sd-pam)`, `Web Content`, `a) b`): `parse_stat` son `)`'a göre bölmeli (Task 1 testi).
3. **cgroup v1 ya da PSI yok** (eski çekirdek, Pi OS eski sürüm): disk/PSI `None` döner, olaylar yalnız iowait/CPU ile çalışır, sayfa "bilinmiyor" gösterir (Task 1 ve Task 2 testleri).
4. **Sınırda dalgalanan değer** (CPU 84↔86 her örnekte): 2 dk sürekli koşulu kırılınca sayaç sıfırlanmalı, olay açılmamalı (Task 2 `test_flapping_does_not_open`).
5. **Bozuk/yarım JSONL satırı** (elektrik kesintisinde yarım yazılmış satır): okuma o satırı atlamalı, uç 500 dönmemeli (Task 3 `test_corrupt_line_skipped`).

---

### Task 1: `/proc` ayrıştırıcıları ve gruplama

**Files:**
- Create: `server/procparse.py`
- Create: `tests/test_procparse.py` (en üstte `sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "server"))`)
- Also add (bu görevin commit'ine): `docs/superpowers/specs/2026-11-30-gorev-yoneticisi-design.md`, bu plan dosyası

**Interfaces:**
- Produces:
  - `parse_stat(text: str) -> dict` → `{"pid", "comm", "state", "ppid", "utime", "stime", "starttime"}` (int'ler tick cinsinden)
  - `parse_status(text: str) -> dict` → `{"uid": int, "rss_kb": int, "threads": int}` (VmRSS yoksa 0)
  - `classify_cgroup(text: str) -> tuple[str, str]` → `(kind, key)`; kind ∈ `"docker" | "service" | "session" | "system"`
  - `parse_io_stat(text: str) -> tuple[int, int]` → toplam `(rbytes, wbytes)` tüm aygıtlar
  - `parse_psi(text: str) -> float | None` → `some avg10`
  - `parse_vmstat_swap(text: str) -> tuple[int, int]` → `(pswpin, pswpout)` sayfa
  - `cpu_percent(prev_ticks: int, cur_ticks: int, dt: float, hz: int = 100) -> float`
  - `PROTECTED_NAMES: tuple[str, ...]` ve `is_protected(pid: int, name: str, kind: str, key: str, panel_pids: set[int], kthread: bool) -> bool`

- [ ] **Step 1: Write the failing tests**

```python
def test_parse_stat_comm_with_spaces_and_parens(self):
    s = parse_stat("4121 (a) b c) S 1 4121 4121 0 -1 4194560 0 0 0 0 250 50 0 0 20 0 1 0 98765 0 0")
    self.assertEqual((s["pid"], s["comm"], s["state"], s["ppid"]), (4121, "a) b c", "S", 1))
    self.assertEqual((s["utime"], s["stime"], s["starttime"]), (250, 50, 98765))

def test_parse_status(self):
    st = parse_status("Name:\tffmpeg\nUid:\t0\t0\t0\t0\nThreads:\t7\nVmRSS:\t  410000 kB\n")
    self.assertEqual(st, {"uid": 0, "rss_kb": 410000, "threads": 7})
    self.assertEqual(parse_status("Name:\tkthreadd\nUid:\t0\t0\t0\t0\nThreads:\t1\n")["rss_kb"], 0)

def test_classify_cgroup(self):
    cid = "a" * 64
    self.assertEqual(classify_cgroup(f"0::/system.slice/docker-{cid}.scope\n"), ("docker", cid))
    self.assertEqual(classify_cgroup(f"0::/docker/{cid}\n"), ("docker", cid))
    self.assertEqual(classify_cgroup("0::/system.slice/nextloom.service\n"), ("service", "nextloom.service"))
    self.assertEqual(classify_cgroup("0::/user.slice/user-1000.slice/session-3.scope\n"), ("session", "session"))
    self.assertEqual(classify_cgroup("0::/user.slice/user-1000.slice/user@1000.service/app.slice/x.scope\n"), ("session", "session"))
    self.assertEqual(classify_cgroup("0::/\n"), ("system", "system"))
    # cgroup v1: cok satir
    self.assertEqual(classify_cgroup(f"12:cpu:/docker/{cid}\n1:name=systemd:/docker/{cid}\n"), ("docker", cid))

def test_parse_io_stat_sums_devices(self):
    self.assertEqual(parse_io_stat("8:0 rbytes=100 wbytes=200 rios=1 wios=2\n179:0 rbytes=5 wbytes=7 rios=0 wios=0\n"), (105, 207))
    self.assertEqual(parse_io_stat(""), (0, 0))

def test_parse_psi(self):
    self.assertEqual(parse_psi("some avg10=12.50 avg60=3.00 avg300=1.00 total=1\nfull avg10=1.00 avg60=0 avg300=0 total=1\n"), 12.5)
    self.assertIsNone(parse_psi(""))

def test_parse_vmstat_swap(self):
    self.assertEqual(parse_vmstat_swap("nr_free_pages 1\npswpin 40\npswpout 9\n"), (40, 9))

def test_cpu_percent(self):
    self.assertAlmostEqual(cpu_percent(1000, 1500, 5.0), 100.0)   # 500 tick / 5 sn / 100 Hz = 1 cekirdek
    self.assertEqual(cpu_percent(1500, 1000, 5.0), 0.0)           # sayac geri gitti (pid yeniden kullanildi)

def test_is_protected(self):
    self.assertTrue(is_protected(1, "systemd", "system", "system", set(), False))
    self.assertTrue(is_protected(50, "kworker/0:1", "system", "system", set(), True))
    self.assertTrue(is_protected(900, "python3", "service", "nextloom.service", {900}, False))
    self.assertTrue(is_protected(901, "sshd", "service", "ssh.service", set(), False))
    self.assertTrue(is_protected(902, "dockerd", "service", "docker.service", set(), False))
    self.assertFalse(is_protected(4121, "ffmpeg", "docker", "a" * 64, set(), False))
```

- [ ] **Step 2: Run to verify they fail**

Run: `python -m unittest discover -s tests -v`
Expected: FAIL / ImportError `procparse`

- [ ] **Step 3: Implement the functions above in `server/procparse.py`**

`parse_stat`: comm = metin `(` ile **son** `)` arası; kalan alanlar boşlukla bölünür (state alan 3, ppid 4, utime 14, stime 15, starttime 22; 1 tabanlı man proc numaralandırması). `classify_cgroup`: önce `0::` satırı, yoksa `name=systemd` satırı, yoksa ilk satır; yolda 64 hex kimlik (`docker-<id>.scope` ya da `/docker/<id>`) → docker; `user.slice` → session; son `.service` bileşeni → service; aksi system. `PROTECTED_NAMES = ("systemd", "sshd", "dockerd", "containerd", "containerd-shim", "containerd-shim-runc-v2", "dbus-daemon", "systemd-journald", "init")`; `is_protected` ayrıca pid 1, `kthread`, `panel_pids` içindekiler, `key == "nextloom.service"`, `name.startswith("systemd")` için True.

- [ ] **Step 4: Run tests, expect PASS**

Run: `python -m unittest discover -s tests -v`

- [ ] **Step 5: Commit**

```bash
git add server/procparse.py tests/test_procparse.py docs/superpowers/specs/2026-11-30-gorev-yoneticisi-design.md docs/superpowers/plans/2026-11-30-gorev-yoneticisi.md
git commit -m "Gorev Yoneticisi: /proc ayristiricilari ve cgroup gruplama"
```

---

### Task 2: Olay algılayıcı ve teşhis metni

**Files:**
- Modify: `server/procparse.py`
- Create: `tests/test_events.py`

**Interfaces:**
- Consumes: yok (saf).
- Produces:
  - `THRESHOLDS: dict` (Global Constraints'teki değerler; anahtarlar `cpu_on, cpu_off, psi_cpu_on, io_on, io_off, psi_io_on, mem_avail_on, swapin_bps_on, start_after, end_after, merge_within` = `85, 70, 40, 25, 15, 30, 8, 1_048_576, 120, 60, 300`)
  - `@dataclass Sample: t: int; cpu: float; iowait: float; psi_cpu: float | None; psi_io: float | None; mem_avail_pct: float; swapin_bps: float; temp: float | None; temp_warn: float; temp_bad: float`
  - `@dataclass Usage: cpu: dict[str, float]; io: dict[str, int]; mem: dict[str, int]` (anahtar = grup etiketi, değer = o örnekteki CPU-saniye / bayt / RSS bayt)
  - `class EventDetector: feed(s: Sample, u: Usage) -> list[dict]` (kapanmış olaylar), `open_events(now: int) -> list[dict]`
  - Olay sözlüğü: `{"kind": "cpu"|"io"|"mem"|"temp", "start": int, "end": int, "peak": float, "culprits": [{"label": str, "share": float}], "diagnosis": str}` (en çok 5 suçlu, `share` 0–100, bir ondalık)
  - `diagnose(kind: str, duration_s: int, culprits: list[dict]) -> str`

- [ ] **Step 1: Write the failing tests**

Test yardımcıları (test dosyasında): `feed_into(det, **series)` ve `feed_series(**series) -> list[dict]` (yeni `EventDetector` ile). `series` anahtarları `Sample` alanlarıdır (`cpu`, `iowait`, `psi_io`, `temp`, ...) ve liste ya da sabit olabilir (`temp_warn=75`); verilmeyen alanlar sakin değer alır (`cpu=5, iowait=1, psi_*=None, mem_avail_pct=50, swapin_bps=0, temp=40, temp_warn=75, temp_bad=85`). `t` 0'dan başlayıp her örnekte 5 artar. `usage_cpu` / `usage_io` / `usage_mem` her örnekte aynı `Usage` olarak verilir; verilmezse boş sözlük. Dönen değer kapanmış olayların hepsidir.

```python
def test_sustained_cpu_opens_and_closes(self):
    # 130 sn %90, sonra 70 sn %10, sonra 310 sn %10 (birlestirme penceresi dolsun)
    evs = feed_series(cpu=[90]*26 + [10]*76, usage_cpu={"immich_server (Docker)": 4.0, "Sistem": 1.0})
    self.assertEqual(len(evs), 1)
    e = evs[0]
    self.assertEqual(e["kind"], "cpu")
    self.assertEqual(e["culprits"][0], {"label": "immich_server (Docker)", "share": 80.0})
    self.assertEqual(e["peak"], 90)

def test_short_spike_ignored(self):
    self.assertEqual(feed_series(cpu=[95]*20 + [5]*100), [])   # 100 sn < 120 sn

def test_flapping_does_not_open(self):
    self.assertEqual(feed_series(cpu=[86, 84]*40 + [5]*100), [])

def test_psi_alone_opens_io(self):
    evs = feed_series(iowait=[5]*30 + [1]*80, psi_io=[35]*30 + [0]*80)
    self.assertEqual([e["kind"] for e in evs], ["io"])

def test_missing_psi_uses_iowait_only(self):
    evs = feed_series(iowait=[30]*30 + [1]*80, psi_io=[None]*110)
    self.assertEqual([e["kind"] for e in evs], ["io"])

def test_merge_within_five_minutes(self):
    evs = feed_series(cpu=[90]*26 + [10]*20 + [90]*26 + [10]*80)   # 100 sn ara < 300 sn
    self.assertEqual(len(evs), 1)

def test_temp_uses_thresholds_from_sample(self):
    evs = feed_series(temp=[86]*26 + [60]*80, temp_warn=75, temp_bad=85)
    self.assertEqual([e["kind"] for e in evs], ["temp"])

def test_open_events_reports_running(self):
    det = EventDetector(); feed_into(det, cpu=[90]*30)
    self.assertEqual([e["kind"] for e in det.open_events(150)], ["cpu"])

def test_diagnose_copy(self):
    self.assertEqual(diagnose("io", 840, [{"label": "immich_server (Docker)", "share": 78.0}]),
                     "Disk darboğazı, 14 dk. En büyük pay: immich_server (Docker) %78.")
    self.assertEqual(diagnose("cpu", 120, [{"label": "a", "share": 35.0}, {"label": "b", "share": 30.0}, {"label": "c", "share": 20.0}]),
                     "İşlemci yükü, 2 dk. Birden fazla servis: a, b, c.")
    self.assertEqual(diagnose("mem", 60, []), "Bellek sıkışması, 1 dk.")
```

- [ ] **Step 2: Run to verify they fail** — `python -m unittest tests.test_events -v`, FAIL.

- [ ] **Step 3: Implement**

Tür başına durum: `above_since`, `below_since`, `active` (start, peak, birikmiş usage), `closing_since`. Koşul doğru → `below_since=None`; `above_since`'ten `start_after` geçince olay aktif (start = `above_since`). Aktifken koşul yanlış → `end_after` dolunca "kapanıyor" durumuna geçer (end = koşulun bittiği an); `merge_within` içinde tekrar `start_after` dolmadan bile koşul geri gelirse aynı olay sürer; dolarsa olay döndürülür. Usage yalnız olay aktifken birikir: CPU ve sıcaklık olayları `u.cpu`, disk `u.io`, bellek `u.mem`'in **en yüksek** değerini (toplam değil) kullanır. Kopya: tür adları `{"cpu": "İşlemci yükü", "io": "Disk darboğazı", "mem": "Bellek sıkışması", "temp": "Aşırı ısınma"}`; dakika = `max(1, round(duration_s/60))`; ilk pay ≥40 → "En büyük pay: {label} %{int(share)}."; aksi ve ≥1 suçlu → "Birden fazla servis: " + ilk 3 etiket virgülle + "."; suçlu yoksa yalnız ilk cümle.

- [ ] **Step 4: Run tests, expect PASS** — `python -m unittest discover -s tests -v`

- [ ] **Step 5: Commit** — `git commit -m "Gorev Yoneticisi: olay algilayici ve teshis metni"`

---

### Task 3: JSONL deposu ve bellek halkası

**Files:**
- Modify: `server/procparse.py`
- Create: `tests/test_store.py` (`tempfile.TemporaryDirectory`)

**Interfaces:**
- Produces:
  - `class BlackboxStore(root: Path)`: `append_event(ev: dict)`, `append_hourly(rec: dict)`, `events(since: int) -> list[dict]` (yeniden eskiye), `hourly(start: int, end: int) -> list[dict]` (eskiden yeniye), `prune(now: int, keep_days: int = 30)`
  - `class Ring(maxlen: int = 720)`: `push(t: int, procs: list[dict], groups: list[dict])`, `at(t: int) -> dict | None` → `{"t", "procs", "groups"}`, en yakın örnek; fark > 10 sn ise `None`

- [ ] **Step 1: Write the failing tests**

```python
def test_events_roundtrip_newest_first(self):
    st.append_event({"start": 100, "end": 200, "kind": "cpu"}); st.append_event({"start": 300, "end": 400, "kind": "io"})
    self.assertEqual([e["kind"] for e in st.events(0)], ["io", "cpu"])
    self.assertEqual([e["kind"] for e in st.events(250)], ["io"])   # end >= since

def test_corrupt_line_skipped(self):
    st.append_event({"start": 1, "end": 2, "kind": "cpu"})
    with open(root / "events.jsonl", "a") as f: f.write('{"start": 5, "en')
    self.assertEqual(len(st.events(0)), 1)

def test_prune_keeps_30_days(self):
    day = 86400
    st.append_hourly({"t": 0}); st.append_hourly({"t": 31 * day})
    st.prune(now=31 * day + 10)
    self.assertEqual([r["t"] for r in st.hourly(0, 40 * day)], [31 * day])

def test_ring_nearest_within_10s(self):
    r = Ring(3); r.push(100, [{"pid": 1}], []); r.push(105, [{"pid": 2}], [])
    self.assertEqual(r.at(104)["procs"], [{"pid": 2}])
    self.assertIsNone(r.at(200))
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Dosyalar `events.jsonl`, `hourly.jsonl`; ilk yazımda klasör 0700, dosya 0600 (`os.chmod`, Windows'ta hata yok sayılır). Budama: geçerli satırları süz, `*.tmp`'ye yaz, `replace`. Halka `deque(maxlen)` + doğrusal arama (720 öğe yeterli).
- [ ] **Step 4: Run all tests, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Gorev Yoneticisi: kara kutu deposu ve bellek halkasi"`

---

### Task 4: Toplayıcı ve okuma uçları (`server/procs.py`)

**Files:**
- Create: `server/procs.py`
- Modify: `server/app.py:802-818` (`import procs` + `procs.register(app, sys.modules[__name__])`)
- Create: `tests/test_collector.py`

**Interfaces:**
- Consumes: Task 1–3'ün tüm fonksiyon/sınıfları; `core.METRICS.latest` (`cpu`, `iowait`, `mem_used`, `mem_total`, `temp`), `core.thresholds()` (`temp_warn`, `temp_bad`), `core.DATA`, `features.sh`, `features.bad`.
- Produces:
  - `class Collector(proc_root: Path = Path("/proc"), cg_root: Path = Path("/sys/fs/cgroup"), store: BlackboxStore, hz: int = os.sysconf("SC_CLK_TCK") ya da 100)`: `sample_once(now: float, metrics: dict, th: dict) -> None`, `full_list() -> list[dict]`, `groups() -> list[dict]`, `names: dict[str, str]` (docker id → ad), `ring: Ring`, `detector: EventDetector`
  - İşlem kaydı (`full_list` ve halka): `{"pid", "starttime", "name", "uid", "user", "cpu", "rss", "ppid", "state", "kind", "key", "label", "protected", "kthread"}`; `full_list` ek olarak `cmd` (cmdline, 300 karakter)
  - Grup kaydı: `{"label", "kind", "key", "cpu", "rss", "read_bps", "write_bps"}` (`read_bps/write_bps` cgroup v1'de `None`)
  - Etiket: docker → `"{ad} (Docker)"` (ad bilinmiyorsa ilk 12 hex), service → birim adı, session → `"Kullanıcı oturumu"`, system → `"Sistem"`
  - Uçlar: spec bölüm 4'teki `GET` uçlarının hepsi; `GET /api/blackbox/events?since=` varsayılan `now-30 gün`, yanıt `{"events": [...], "open": [...]}`; `GET /api/blackbox/hourly?day=YYYY-MM-DD` (sunucu yerel saati); `GET /api/blackbox/at?t=`

- [ ] **Step 1: Write the failing tests** (`tests/test_collector.py`, sahte `/proc` ve cgroup ağacı tempdir'de; `procs.py` aiohttp import ettiği için test `procs`'u aiohttp yoksa `skipTest` ile atlar)

```python
def test_sample_groups_and_cpu(self):
    make_proc(root, 4121, comm="ffmpeg", utime=0, cg=f"0::/system.slice/docker-{CID}.scope")
    c = Collector(proc_root=root, cg_root=cg, store=store, hz=100); c.names = {CID: "immich_server"}
    c.sample_once(0.0, METRICS, TH); bump_utime(root, 4121, 500); c.sample_once(5.0, METRICS, TH)
    g = {x["label"]: x for x in c.groups()}
    self.assertAlmostEqual(g["immich_server (Docker)"]["cpu"], 100.0)

def test_sample_tolerates_vanished_pid(self):
    make_proc(root, 10, comm="x", cg="0::/\n"); (root / "10" / "stat").unlink()
    Collector(proc_root=root, cg_root=cg, store=store).sample_once(0.0, METRICS, TH)   # hata firlatmaz

def test_io_rate_from_cgroup(self):
    write_io(cg, f"system.slice/docker-{CID}.scope", r=0, w=0); c.sample_once(0.0, METRICS, TH)
    write_io(cg, f"system.slice/docker-{CID}.scope", r=0, w=5_000_000); c.sample_once(5.0, METRICS, TH)
    self.assertEqual(g["immich_server (Docker)"]["write_bps"], 1_000_000)

def test_hourly_written_on_hour_change(self):
    c.sample_once(3599.0, METRICS, TH); c.sample_once(3604.0, METRICS, TH)
    self.assertEqual(len(store.hourly(0, 7200)), 1)
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement `Collector` ve `register(app, core)`.**
  - Döngü `app.cleanup_ctx` ile (mevcut `sampler` deseni); her tur `time.perf_counter` ile ölçülür, 250 ms aşımında aralık 10 sn + tek `print(..., file=sys.stderr)`.
  - Docker adları 60 sn'de bir `F.sh("docker", "ps", "--no-trunc", "--format", "{{.ID}} {{.Names}}")`.
  - `uid → user` için `pwd.getpwuid` önbellekli (yalnız `procs.py`'de).
  - Saat değişince `store.append_hourly({"t": saat_başı, "cpu": ilk5, "mem": ilk5, "io": ilk5})`, her öğe `{"label", "value"}`; günde bir `store.prune`.
  - `Sample`: `mem_avail_pct = 100 - 100*mem_used/mem_total`, `swapin_bps` = `pswpin` farkı × 4096 / dt, PSI dosyaları yoksa `None`.
  - Kapanan olaylar `store.append_event`; halkaya CPU'ya göre ilk 5 işlem + diske göre ilk 3 grup.
  - `/api/procs` ve `/api/procs/{pid}` her istekte taze `full_list`/detay okur (`cmdline`, `threads`, çalışma süresi = uptime − starttime/hz). Portlar spec'te "yetki varsa": `/proc/<pid>/fd` okunamazsa alan `null`.
- [ ] **Step 4: Run all tests, expect PASS.** Sonra sunucuda: `sudo systemctl restart nextloom && curl -sk -b ... https://localhost/api/procs | head -c 400` → JSON listesi.
- [ ] **Step 5: Commit** — `git commit -m "Gorev Yoneticisi: toplayici, kara kutu ve okuma uclari"`

---

### Task 5: Korumalı sonlandırma ucu

**Files:**
- Modify: `server/procs.py`
- Modify: `tests/test_collector.py`

**Interfaces:**
- Consumes: `is_protected`, `parse_stat`, `F.reauth(core, request, pw)`, `F.sh(..., sudo=True, mut=True)`, `core.audit`.
- Produces: `POST /api/procs/{pid}/signal` gövde `{"starttime": int, "sig": "term"|"kill", "password": str}`; saf yardımcı `check_signal(proc_root: Path, pid: int, starttime: int, panel_pids: set[int]) -> str | None` (hata metni ya da `None`).

- [ ] **Step 1: Write the failing tests**

```python
def test_check_signal_rejects_reused_pid(self):
    make_proc(root, 4121, comm="ffmpeg", starttime=500)
    self.assertEqual(check_signal(root, 4121, 499, set()), "İşlem artık yok ya da değişti.")

def test_check_signal_rejects_protected(self):
    make_proc(root, 77, comm="sshd", cg="0::/system.slice/ssh.service\n")
    self.assertEqual(check_signal(root, 77, START, set()), "Bu işlem korumalı; sonlandırılamaz.")

def test_check_signal_ok(self):
    make_proc(root, 4121, comm="ffmpeg", starttime=500)
    self.assertIsNone(check_signal(root, 4121, 500, set()))
```

- [ ] **Step 2: Run, expect FAIL.**
- [ ] **Step 3: Implement.** Sıra: `reauth` → `sig` doğrulama → `check_signal` (panel_pids = `{os.getpid(), os.getppid()}`) → işlem panel kullanıcısınınsa `os.kill`, değilse `F.sh("kill", "-TERM"|"-KILL", str(pid), sudo=True, mut=True)`; sudo başarısızsa `F.bad("Bu işlemi sonlandırmak için yetki yok (parolasız sudo kurulu değil).", 403)`. Başarıda `core.audit(request, "islem.sonlandir", f"{pid} {name} {sig}")`.
- [ ] **Step 4: Run all tests, expect PASS.**
- [ ] **Step 5: Commit** — `git commit -m "Gorev Yoneticisi: korumali islem sonlandirma"`

---

### Task 6: Görevler sayfası (arayüz)

**Files:**
- Create: `web/pages4.js`
- Modify: `web/index.html` (`v-system` bölümünden sonra `<section id="v-tasks" class="view" hidden>`; `pages3.js`'ten sonra `<script src="/pages4.js"></script>`)
- Modify: `web/app.js:96` (İzleme grubunda `["system", "Sistem"]`'den sonra `["tasks", "Görevler"]`)
- Modify: `web/i18n4.js` (yeni metinlerin EN karşılıkları)
- Modify: `web/pages.css` (tablo/grup satırı stilleri, mevcut değişkenlerle)

**Interfaces:**
- Consumes: Task 4–5 uçları; mevcut `getJson`, `postJson`, `askPassword`, `every`, `h`, `$`, `fmtBytes`, `toast`.
- Produces: `PAGES.tasks`; `window.openTaskHistory(eventStart?: number)` (Task 7 bandı çağırır: Geçmiş sekmesini açar, verilen olayı genişletir).

- [ ] **Step 1: Sayfayı kur.** Sekmeler **Canlı** / **Geçmiş**; arama kutusu; gruplama radyosu (Servise göre varsayılan / Düz liste / Ağaç). Spec bölüm 6'daki taslak düzen. Sütunlar: Ad, PID, Kullanıcı, CPU, RAM, (grup satırında) Disk okuma/yazma. Başlığa tıklama sıralar; çekirdek iş parçacıkları "Çekirdek iş parçacıklarını göster" kutusuyla açılır (varsayılan kapalı). Seçimler `localStorage` (`hl_tasks_*`, try/catch).
- [ ] **Step 2: `[⋯]` detay paneli.** Komut satırı, çalışma süresi, iş parçacığı, portlar; "Sonlandır" / "Zorla sonlandır". `protected` ise düğmeler pasif + "Korumalı işlem". `kind === "docker"` ise iletişim kutusunda uyarı: "Bu işlem bir Docker konteynerine ait; sonlandırmak konteyneri durdurabilir ya da yeniden başlatabilir. Bunun yerine Servisler sayfasından yeniden başlatmayı düşünün." + `#services` bağlantısı. Parola `askPassword` ile.
- [ ] **Step 3: Geçmiş sekmesi.** Olay listesi (açık olay en üstte "sürüyor" rozetiyle), tür simgesi, zaman, süre, `diagnosis`; açılınca suçlular ve payları. Altında gün seçici (son 30 gün) + saatlik tablo: Saat | En çok CPU | En çok RAM | En çok disk. cgroup v1'de disk sütunu "bilinmiyor".
- [ ] **Step 4: Elle doğrula** (sunucuya kopyala, panel kendiliğinden yeniden başlar): Görevler sayfası açılıyor; arama ve sıralama çalışıyor; `sleep 600 &` işlemini SSH'tan başlatıp panelden sonlandır → kayboluyor, Etkinlik'te `islem.sonlandir` görünüyor; `sshd` satırında düğme pasif; dil EN'e alınınca yeni metinler İngilizce; telefon genişliğinde (375 px) yatay kaydırma yok.
- [ ] **Step 5: Commit** — `git commit -m "Gorev Yoneticisi: Gorevler sayfasi"`

---

### Task 7: Genel Bakış entegrasyonu, Sistem sayfası, Yardım

**Files:**
- Modify: `web/app.js` (`showOverview`, `loadOverview`, `drawLines`)
- Modify: `web/index.html` (Genel Bakış başlığının altına `<div id="bbBanner" hidden></div>`)
- Modify: `server/system.py:215-221` (`procs` toplama ve `res["procs"]` kaldırılır)
- Modify: `web/pages2.js:~175-182` (işlem tablosu yerine "Tüm işlemler için Görevler →" `#tasks` bağlantısı)
- Modify: `web/help.js` + `web/help_en.js` (yeni rehber "Sunucu neden yavaşladı?", id `yavaslama`), `web/i18n4.js`

**Interfaces:**
- Consumes: `/api/blackbox/events`, `/api/blackbox/at`, `window.openTaskHistory`.

- [ ] **Step 1: Bant.** `showOverview` içinde 60 sn'de bir `/api/blackbox/events?since=<son ziyaret>`; son ziyaret `localStorage["hl_bb_seen"]` (yoksa şimdi − 24 saat). Olay varsa: "Son ziyaretinden beri N olay. En son: {diagnosis}" + "Ayrıntılar" → `openTaskHistory(start)`; tıklayınca `hl_bb_seen = now`. Olay yoksa bant gizli.
- [ ] **Step 2: Grafik.** `drawLines`'a isteğe bağlı `bands: [{start, end, kind}]` parametresi: son 1 saatlik pencereye düşen olaylar yarı saydam şerit (tür rengi mevcut CSS değişkenlerinden). Kanvasa tıklama → x'ten `t` hesapla (`metrics.history` zaman damgalarıyla) → `/api/blackbox/at?t=` → küçük açılır kutuda ilk 5 işlem (ad, etiket, CPU, RAM) ve ilk 3 disk grubu; veri yoksa "Bu an için kayıt yok".
- [ ] **Step 3: Sistem sayfası ve Yardım.** Tabloyu bağlantıyla değiştir, `system.py`'den `procs` alanını kaldır. Yardım rehberi: dört kasma türü, kara kutunun neyi kaydettiği (30 gün, olay + saatlik özet), disk suçlusunun servis düzeyinde olduğu, sonlandırma korumaları.
- [ ] **Step 4: Elle doğrula.** Sunucuda `stress-ng --cpu 0 --timeout 200s` (ya da `yes > /dev/null` × çekirdek sayısı, 200 sn) → ~2 dk sonra Görevler > Geçmiş'te açık olay "sürüyor"; bitip 6 dk geçince kapanmış olay `events.jsonl`'da; Genel Bakış bandı görünüyor; grafikte şerit var, şeride tıklayınca `stress-ng`/`yes` ilk sırada. `dd if=/dev/zero of=~/t bs=1M count=8000 oflag=direct` → disk olayı ve suçlu "Kullanıcı oturumu". Panel CPU'su: `pidstat -p $(pgrep -f server/app.py) 5 12` ortalama < %2.
- [ ] **Step 5: Commit** — `git commit -m "Gorev Yoneticisi: Genel Bakis bandi, grafik olay seridi, yardim"`
