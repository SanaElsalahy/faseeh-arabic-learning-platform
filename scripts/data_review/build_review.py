"""Review page v2: neutral-topic MSA sources with measured voice checks."""
import base64, html, json, pathlib, re, sys

SP = pathlib.Path(sys.argv[1]); OUTFILE = pathlib.Path(sys.argv[2]); FLEURS_DIR = pathlib.Path(sys.argv[3])
POOL = json.loads((SP / "screen_pool.json").read_text(encoding="utf-8"))
AGG = json.loads((SP / "aggregate.json").read_text(encoding="utf-8"))
OLD = (pathlib.Path(__file__).resolve().parents[2] / "docs" / "data-review" / "msa-sources-round1.html").read_text(encoding="utf-8")
STYLE = re.search(r"<style>(.*?)</style>", OLD, re.S).group(1)
LEVELS = ["A1", "A2", "B1", "B2", "C1", "C2"]
e = html.escape
SRC = AGG["sources"]
SAMPLES = SP / "review_samples"


def audio(path: pathlib.Path) -> str:
    return "data:audio/mpeg;base64," + base64.b64encode(path.read_bytes()).decode()


def bars(levels: dict) -> str:
    top = max(levels.values()) or 1
    cells = "".join(
        f'<div class="bar"><div class="bar-n">{levels.get(lv, 0):,}</div><div class="bar-track">'
        f'<div class="bar-fill" style="height:{0 if not levels.get(lv) else max(4, round(levels[lv] / top * 100))}%"></div></div>'
        f'<div class="bar-l">{lv}</div></div>' for lv in LEVELS)
    return f'<div class="bars" role="img" aria-label="Neutral sentences per estimated level">{cells}</div>'


def meter(label: str, value: float, threshold: float) -> str:
    pct = round(value * 100)
    tone = "good" if value >= threshold else "bad"
    return (f'<div class="meter"><div class="meter-top"><span>{e(label)}</span><b class="{tone}">{pct}%</b></div>'
            f'<div class="meter-track"><div class="meter-fill {tone}" style="width:{pct}%"></div>'
            f'<div class="meter-mark" style="left:{round(threshold * 100)}%" title="pass mark"></div></div></div>')


def sample_list(key: str) -> str:
    items = AGG["samples"].get(key, [])
    if not items:
        return ""
    lis = "".join(f'''<li class="sample"><span class="lv">{e(s["level"] or "–")}</span>
  <p class="ar" lang="ar" dir="rtl">{e(s["text"]) if s["text"] else '<span class="muted-en">Passage from the audiobook (transcript to be aligned)</span>'}</p>
  <audio controls preload="none" src="{audio(SAMPLES / s["file"])}"></audio></li>''' for s in items)
    return f'<details><summary>Listen to samples ({len(items)})</summary><ul class="samples">{lis}</ul></details>'


MSA_MIN, CLAR_MIN = AGG["thresholds"]
CARDS = [
    dict(key="asc", name="Arabic Speech Corpus", ar="مدونة الكلام العربي", licence="CC BY 4.0",
         what="Studio recordings of Al Jazeera Learn sentences (science, culture, sport, economy), fully vowelled. One professional male voice.",
         notes=["Transcripts are written as pronounced; we convert them to standard spelling on import.",
                "959 nonsense pronunciation drills in the corpus are excluded."],
         url="https://en.arabicspeechcorpus.com/"),
    dict(key="iraqi_msa", name="Iraqi TTS Corpus, MSA part", ar="مدونة حيدر للفصحى", licence="CC BY 4.0",
         what="1,760 fully vowelled MSA news sentences (environment, sport, health, science, culture) read in a studio by one male reader. Sentences follow each other within articles, so they can be joined into passages.",
         notes=["The corpus also has an Iraqi-dialect part; we would use only the MSA folder."],
         url="https://github.com/hayderkharrufa/iraqi-dialect-tts-corpus"),
    dict(key="cv18", name="Mozilla Common Voice 18", ar="الأصوات المشتركة", licence="CC0",
         what="Volunteers reading short everyday sentences (many from Tatoeba). The only large source of A1–A2 material.",
         notes=["About 40% of its sentences are religious (Qur'an verses and classical sayings) and are removed.",
                "Only speakers who pass the voice check are used; everyone else is excluded."],
         url="https://commonvoice.mozilla.org/ar"),
    dict(key="nahwai", name="Nahw.ai Tashkeel Speech", ar="نحو", licence="CC BY 4.0",
         what="Short fully vowelled sentences read by native speakers. Already in Faseeh for A1–B1.",
         notes=["Small (144 neutral sentences); speakers are filtered by the same voice check."],
         url="https://huggingface.co/datasets/NahwAI/arabic-tashkeel-speech"),
    dict(key="kalila", name="Kalila wa Dimna (LibriVox)", ar="كليلة ودمنة", licence="Public domain",
         what="Ibn al-Muqaffa's animal fables read by LibriVox volunteers: classical prose without religious or political themes. A source of long C1–C2 passages.",
         notes=["Classical language, so better for advanced learners than for everyday Arabic.",
                "Transcripts must be aligned with the public-domain text before use (automatic, then spot-checked)."],
         url="https://archive.org/details/kalilawadimna_2608_librivox"),
]


def card(c: dict) -> str:
    key = c["key"]; s = SRC.get(key, {}); pool = POOL.get(key, {})
    unit = "tracks" if key == "kalila" else "speakers"
    passed, total = s.get("passed", 0), s.get("speakers", 0)
    tone = "good" if total and passed == total else ("warn" if passed else "bad")
    verdict = (f"Voice check passed" if tone == "good" else f"{passed} of {total} {unit} pass" if passed else "Voice check failed")
    removed = pool.get("removed", {})
    rem = f'{removed.get("religion", 0):,} religious and {removed.get("politics", 0):,} political sentences removed' if removed else "Topics checked by listening"
    levels = pool.get("levels") or {"C1": 0, "C2": 0}
    level_block = (f'<div class="dist"><p class="label">Neutral sentences per level</p>{bars(levels)}</div>' if pool.get("levels")
                   else '<div class="dist"><p class="label">Levels</p><p>Long passages for C1–C2, built from 26 chapters.</p></div>')
    notes = "".join(f"<li>{e(n)}</li>" for n in c["notes"])
    return f'''<article class="cand" id="{key}">
  <header class="cand-h"><div><h3>{e(c["name"])}</h3><p class="ar sub" lang="ar" dir="rtl">{e(c["ar"])}</p></div>
    <span class="pill {tone}">{e(verdict)}</span></header>
  <p>{e(c["what"])}</p>
  <div class="cand-body">
    <div class="checks">
      {meter("Sounds like MSA (median)", s.get("median_msa", 0), MSA_MIN)}
      {meter("Clarity (median)", s.get("median_clarity", 0), CLAR_MIN)}
      <dl class="facts"><dt>Licence</dt><dd>{e(c["licence"])}</dd>
        <dt>Checked</dt><dd>{s.get("clips", 0)} clips from {total} {unit}</dd>
        <dt>Topics</dt><dd>{e(rem)}</dd>
        <dt>Kept</dt><dd>{pool.get("kept", "–") if key != "kalila" else "26 chapters"}{" neutral sentences" if key != "kalila" else ""}</dd></dl>
    </div>
    {level_block}
  </div>
  <ul class="caveats">{notes}</ul>
  {sample_list(key)}
  <p class="links"><a href="{c["url"]}" target="_blank" rel="noopener">Source</a></p>
</article>'''


fleurs = AGG.get("fleurs", [])
fleurs_eg = [f for f in fleurs if f["accent_top"] == "Egyptian"]
control_file = FLEURS_DIR / (fleurs_eg[0]["file"] if fleurs_eg else sorted(p.name for p in FLEURS_DIR.glob("*.mp3"))[0])
rejected = "".join(f'''<li class="sample"><span class="lv bad-lv">{e(r["accent"])}</span>
  <p class="ar" lang="ar" dir="rtl">{e(r["text"]) or "Audiobook passage"}</p>
  <audio controls preload="none" src="{audio(SAMPLES / r["file"])}"></audio>
  <p class="why">{e({"cv18": "Common Voice", "nahwai": "Nahw.ai", "kalila": "Kalila wa Dimna"}[r["source"]])} · sounds like MSA {round(r["p_msa"] * 100)}% · clarity {round(r["clarity"] * 100)}%</p></li>''' for r in AGG.get("rejected", []))

kept = {k: POOL.get(k, {}).get("levels", {}) for k in ("asc", "iraqi_msa", "cv18", "nahwai")}
def lv_sum(lv, keys): return sum(kept[k].get(lv, 0) for k in keys)
cv_note = f'{SRC.get("cv18", {}).get("passed", 0)} of {SRC.get("cv18", {}).get("speakers", 0)}'
PLAN = [
    ("A1", f"Common Voice (passing speakers) + Nahw.ai", f'{lv_sum("A1", ["cv18", "nahwai"]):,}', "warn", "Enough, from volunteer voices only"),
    ("A2", "Iraqi MSA + Common Voice + Nahw.ai + Arabic Speech Corpus", f'{lv_sum("A2", ["cv18", "nahwai", "iraqi_msa", "asc"]):,}', "good", "Plenty"),
    ("B1", "Iraqi MSA + Arabic Speech Corpus + Common Voice", f'{lv_sum("B1", ["cv18", "nahwai", "iraqi_msa", "asc"]):,}', "good", "Plenty"),
    ("B2", "Arabic Speech Corpus + Iraqi MSA + Common Voice", f'{lv_sum("B2", ["cv18", "iraqi_msa", "asc"]):,}', "good", "Plenty"),
    ("C1", "Arabic Speech Corpus + Iraqi MSA (long sentences, joined pairs)", f'{lv_sum("C1", ["iraqi_msa", "asc"]):,}+', "good", "Enough"),
    ("C2", "Joined news passages (Iraqi MSA, 3–5 sentences) + Kalila wa Dimna", "≈ 400 passages", "good", "Enough, built from passages"),
]
plan_rows = "".join(f'<tr><th scope="row"><span class="lv">{lv}</span></th><td>{e(src)}</td><td class="num">{n}</td><td><span class="dot {t}"></span>{e(st)}</td></tr>'
                    for lv, src, n, t, st in PLAN)

total_kept = sum(POOL.get(k, {}).get("kept", 0) for k in ("asc", "iraqi_msa", "cv18", "nahwai"))
total_removed = sum(sum(POOL.get(k, {}).get("removed", {}).values()) for k in ("asc", "iraqi_msa", "cv18", "nahwai"))
EXTRA_CSS = """
.checks { display: grid; gap: 14px; align-content: start; }
.meter { display: grid; gap: 4px; }
.meter-top { display: flex; justify-content: space-between; font-size: .88rem; color: var(--muted); }
.meter-top b { font-variant-numeric: tabular-nums; }
.meter-top b.good { color: var(--good); } .meter-top b.bad { color: var(--bad); }
.meter-track { position: relative; height: 8px; background: var(--sage); border-radius: 999px; }
.meter-fill { height: 100%; border-radius: 999px; }
.meter-fill.good { background: var(--good); } .meter-fill.bad { background: var(--bad); }
.meter-mark { position: absolute; top: -3px; width: 2px; height: 14px; background: var(--text); opacity: .55; }
.steps { list-style: none; margin: 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
.step { background: var(--surface); border: 1px solid var(--line); border-radius: 10px; padding: 16px; display: grid; gap: 6px; align-content: start; }
.step .n { font-size: .74rem; letter-spacing: .09em; text-transform: uppercase; color: var(--gold); font-weight: 600; }
.dropped { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; list-style: none; margin: 0; padding: 0; }
.dropped li { border: 1px dashed var(--line); border-radius: 10px; padding: 14px 16px; display: grid; gap: 4px; }
.dropped b { color: var(--bad); font-weight: 600; }
.bad-lv { background: var(--gold-soft); color: var(--bad); min-width: 4.5em; }
.why { grid-column: 2; color: var(--muted); font-size: .84rem; }
.muted-en { font-family: var(--f-body); color: var(--muted); font-size: .9rem; }
"""

PAGE = f'''<title>Faseeh MSA Sources</title>
<meta name="claude:viewport-fit-sides" content="cover">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;500;600&family=Inter:wght@400;500;600&family=Amiri:wght@400;700&display=swap">
<style>{STYLE}{EXTRA_CSS}</style>
<div class="wrap">
<header class="hero">
  <p class="eyebrow">Faseeh · data review · round 2 · 19 Nov 2026</p>
  <h1>Neutral MSA recordings, screened by topic and by voice</h1>
  <p class="quote ar" lang="ar" dir="rtl">فصحى واضحة، بلا سياسة ولا دين، لكل المستويات</p>
  <p class="lede">Religious and political sentences are removed from every source, and every voice was measured with an Arabic accent model and a speech recogniser. Levels A1–C2 come from different datasets, as agreed.</p>
</header>

<section aria-labelledby="sum">
  <div class="section-h"><h2 id="sum">At a glance</h2></div>
  <div class="summary">
    <div class="stat"><b>{total_kept:,}</b><span>neutral MSA sentences across four datasets</span></div>
    <div class="stat"><b>{total_removed:,}</b><span>religious or political sentences removed</span></div>
    <div class="stat"><b>{SRC.get("asc", {}).get("passed", 0) + SRC.get("iraqi_msa", {}).get("passed", 0)} studio voices</b><span>scored 96–100% MSA and about 90% clarity</span></div>
    <div class="stat"><b>{cv_note}</b><span>Common Voice speakers pass the voice check</span></div>
  </div>
  <div class="compare">
    <p><strong>Control:</strong> this FLEURS clip (current data) was flagged <em>Egyptian</em> by the accent model. {len(fleurs_eg)} of {len(fleurs)} FLEURS clips tested were.</p>
    <audio controls preload="none" src="{audio(control_file)}"></audio>
  </div>
</section>

<section aria-labelledby="how">
  <div class="section-h"><h2 id="how">How each recording was checked</h2></div>
  <ol class="steps">
    <li class="step"><span class="n">Step 1 · Topic</span><h4>No religion or politics</h4><p>Sentences are removed if they contain religious or political vocabulary, or share any three-word phrase with the Qur'an or with classical religious prose.</p></li>
    <li class="step"><span class="n">Step 2 · Level</span><h4>A1–C2 estimate</h4><p>Faseeh's level estimator (sentence length plus word difficulty from the BAREC corpus). C2 uses joined passages, because single sentences rarely reach it.</p></li>
    <li class="step"><span class="n">Step 3 · Voice</span><h4>Clear, neutral MSA</h4><p>Each speaker passes only if the median of their clips sounds like MSA (≥ {round(MSA_MIN * 100)}%, accent model) and is clearly understood (≥ {round(CLAR_MIN * 100)}%, Whisper word confidence).</p></li>
  </ol>
</section>

<section aria-labelledby="cands">
  <div class="section-h"><h2 id="cands">Sources that remain</h2>
  <p class="lede">Bars show neutral sentences only. Samples come from speakers who passed.</p></div>
  {"".join(card(c) for c in CARDS)}
</section>

<section aria-labelledby="rej">
  <div class="section-h"><h2 id="rej">Voices the check rejected</h2>
  <p class="lede">For comparison: examples the system would exclude automatically.</p></div>
  <ul class="samples">{rejected}</ul>
</section>

<section aria-labelledby="drop">
  <div class="section-h"><h2 id="drop">Dropped since round 1</h2></div>
  <ul class="dropped">
    <li><b>ClArTTS</b><span>Religious book (Adab al-Dunya wal-Din).</span></li>
    <li><b>FLEURS (current)</b><span>Egyptian accent on part of the clips.</span></li>
    <li><b>Tabai al-Istibdad (LibriVox)</b><span>Political treatise.</span></li>
  </ul>
</section>

<section aria-labelledby="plan">
  <div class="section-h"><h2 id="plan">Level coverage from the remaining sources</h2>
  <p class="lede">Candidate sentences before final selection; Faseeh uses about 20–40 items per level and task.</p></div>
  <div class="table-wrap"><table>
    <thead><tr><th scope="col">Level</th><th scope="col">Sources</th><th scope="col">Candidates</th><th scope="col">Status</th></tr></thead>
    <tbody>{plan_rows}</tbody>
  </table></div>
</section>

<section aria-labelledby="writing">
  <div class="section-h"><h2 id="writing">Writing</h2>
  <p class="lede">The same screened recordings become dictation exercises at every level, so writing gets neutral MSA audio too. Translation items keep using Tatoeba with the same topic filter.</p></div>
</section>

<section class="decide" aria-labelledby="dec">
  <h2 id="dec">What I need you to decide</h2>
  <ol>
    <li><strong>Approve the remaining sources</strong> after listening: Arabic Speech Corpus, Iraqi MSA, Common Voice (passing speakers only), Nahw.ai (passing speakers), Kalila wa Dimna for C1–C2.</li>
    <li><strong>Kalila wa Dimna</strong> is classical prose (fables). Keep it for C2, or use only joined modern news passages?</li>
    <li><strong>Pass marks:</strong> keep {round(MSA_MIN * 100)}% MSA and {round(CLAR_MIN * 100)}% clarity, or make them stricter?</li>
  </ol>
  <p class="method">Voice scores: badrex/mms-300m-arabic-dialect-identifier (MSA, Egyptian, Gulf, Levantine, Maghrebi) and faster-whisper small, on clips of 3 seconds or more, median per speaker. Topic filter: keyword lists plus three-word overlap with the Tanzil Qur'an text and the ClArTTS book. Saudi community-education materials (العربية بين يديك, KSGAAL) still need permission and are covered in round 1.</p>
</section>
</div>
'''
OUTFILE.write_text(PAGE, encoding="utf-8")
print(OUTFILE, round(OUTFILE.stat().st_size / 1e6, 2), "MB")
