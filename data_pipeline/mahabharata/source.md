# Mahābhārata source text for the Sanskrit study app: handoff for Claude Code

Exported from a Claude cloud session (Oct–Nov 2026) so the work can continue locally in Claude Code. It mirrors the structure of the Vālmīki Rāmāyaṇa handoff (Part A of `sanskrit_study_app_handoff.md`), so the two epics can share one pipeline and one schema. Sections 3 and 4 were checked by a browsing agent on 2026-11-01 (read-only; no registration, no logins, no forms, only small sample files read). Everything below was observed, or is marked "not verified".

## Standing instruction from the user

> Never make assumptions, always ask clarifying questions. Only make assumptions when I state them explicitly. Always use pop ups to clarify these questions

In Claude Code, use the AskUserQuestion tool for clarifications and don't guess. (Later in the session the user also said "don't ask for permission, just proceed" about the background research. For the build itself, keep asking when a choice would change the data.)

## General notes

- The cloud sandbox blocked most hosts for shell downloads (HTTP 403 via proxy). Nothing was bulk-downloaded; the agent read sources through a real browser (Claude in Chrome) and small samples. Test download access on the local machine.
- Counts, sizes and spellings below come from page text and HTTP headers, not from parsing the full files. Re-check them against the real files.

---

## 1. Goal and decisions made

The user has built an **internal app for studying Sanskrit text** and wants the **most accurate direct text input**: Devanagari, copy-pasteable, with verse-level structure and proper punctuation (danda ।, double danda ॥). For the Mahābhārata they asked for:

- **Both traditions, to compare:** the BORI Critical Edition and the traditional Southern/vulgate text.
- **Scope:** all 18 parvans **plus the Harivaṃśa** (the khila, or supplement).
- **Script:** Devanagari (carried over from the Rāmāyaṇa decisions).
- **Licensing:** "anything works" was said for the Rāmāyaṇa. Here the licence matters more (see 2.3).
- **Goal:** combine several source texts into **one unified, cross-checked text**.
- The recension for the Rāmāyaṇa was "not sure"; the user chose "both, so I can compare" for the Mahābhārata.

The standard texts:
- **BORI Critical Edition:** Bhandarkar Oriental Research Institute, Pune, 1933–66 (Sukthankar, Belvalkar, Vaidya and others). About 73,800 verses.
- **Kumbakonam (Southern recension) edition:** T. R. Krishnacharya and T. R. Vyasacharya, Nirnayasagar Press, Bombay, 1906–1914 (dates vary by source). About 96,600 verses.
- **Sastri-Vavilla Southern edition:** P. P. S. Sastri, Madras, 1931–33. About 95,300 verses.
- **Harivaṃśa critical edition:** P. L. Vaidya, BORI, 1969–71.

## 2. Key learnings

### 2.1 Which source to use for the Critical Edition
**Smith's Devanagari files at bombay.indology.info** are the best available. They are the hand-checked BORI text: Muneo Tokunaga typed the edition (late 1980s–early 1990s), John Smith automatically rejoined split compounds in 1995 (about 75% fixed), and then a funded BORI team of five assistants corrected the whole text with all work done in duplicate and collated by Smith. Every other copy found is older, Roman-only, view-only, or catalogue-only.

### 2.2 The text is not raw Tokunaga
Unlike the Rāmāyaṇa file set (whose editor says it "still contains many errors"), the Mahābhārata README says: "as accurate as possible, but errors may well still appear". A June 2026 notice on the supplements page says the text is "now considered to be in its final form" after **535 corrections since March 1999**, most from user reports, with none reported for over two years. Per-parvan "Last updated" dates run from 2001 to October 2026.

### 2.3 Licence is the main risk
The README says the electronic text is © BORI (1999), "authorised and regularly updated text is available only via" Smith's statement page. File headers: "Electronic text (C) Bhandarkar Oriental Research Institute, Pune, India, 1999" (supplements: 2001). **No open licence, and no explicit grant to redistribute or embed it in another app.** Sanskrit Documents mirrors carry "personal studies and research only; commercial use prohibited as a gentleman's agreement". The Zürich Harivaṃśa files are research-only with BORI holding the copyright. **Get written permission from BORI before shipping the text in an app that others can use.** The README gives Smith's contact (jds10 at cam.ac.uk, obfuscated three ways). Whether BORI has a formal permission process was not verified.

### 2.4 The files have no danda marks
Counts in `MBh01.txt`: U+0964 (।) = 0, U+0965 (॥) = 0. Punctuation is only the semicolon between pādas of triṣṭubh lines. There are no verse numbers inside the text. The app must **generate dandas and verse-end marks from the IDs**.

### 2.5 Deliberate differences from the printed edition
The README lists about 70 places where the electronic text deliberately corrects a typographical error in the printed CE (with manuscript evidence from Phillip Ernest), and says all printed errata are already applied. It also normalises some spellings: छत्र, सत्र, पत्र are always written with a single "t" (the printed edition has "tt" in places); कार्त्तिक(eya) and छित्त्वा are normalised; internal avagraha in forms like यशोऽर्थ is removed and double avagraha is standardised; both द्वंद्व and द्वन्द्व appear; in the Devanagari files forms like किंचित् are single words. **When checking against scans, expect these departures and do not "correct" them back automatically.**

### 2.6 Smith's date oddities
`MBh01.txt` and welcome.html say "Last updated: Thu Aug 22 2026", but 22 August 2026 is a Saturday (22 Aug 2024 was a Thursday). Several 2026 dates (Aug 22, Sep 22, Oct 30) postdate the June 2026 "final form" notice, and the README is stamped 30 Oct 2026 while Supp00 is stamped 31 Oct 2026. Every parvan file's HTTP Last-Modified is the same server deployment time (Fri, 30 Oct 2026 16:38 GMT), so **use the in-file date, not the header, to detect changes.**

### 2.7 Southern text: use SARIT; beware the 15/16 swap
The best Southern source is the SARIT TEI XML on GitHub. In the Sanskrit Documents Southern ITRANS files, the contents of parvans 15 and 16 look **swapped**: `mbhK15.itx` is titled Āśramavāsika but its body starts with the Mausala parva, and `mbhK16.itx` the reverse. Manipal and the scan list use the normal order. The cause (SARIT XML or the conversion) was not determined.

### 2.8 No clean northern vulgate text
No Devanagari text of the Bombay/Calcutta vulgate with Nīlakaṇṭha's commentary was found on these sites. Only scans (the Bhavadipa edition, Gopal Narayan & Co., Bombay, 1901, six Internet Archive PDFs) and DharmicData JSON whose source is unclear.

### 2.9 Mahābhārata and Rāmāyaṇa differ in structure
| | Rāmāyaṇa (Smith, Baroda CE) | Mahābhārata (Smith, BORI CE) |
|---|---|---|
| ID | 8 characters, e.g. `5001001a` | 9 characters, e.g. `01001000a` |
| Parts | kāṇḍa (1 digit), sarga (3), verse (3), letter | parvan (2 digits), adhyāya (3), verse (3), letter |
| Line | half-verse (~16 syllables), letters a / c / e | two pādas per line, labelled by the first pāda (a / c / e); triṣṭubh pādas joined by ";" |
| Prose / headers | not observed | prose: capital letter (A–H seen); speaker lines: last ID character is a space |
| Dandas | none | none |
| Editorial status | "still contains many errors" | hand-checked by BORI team; "final form" notice |

The app needs **one common ID scheme** (for example `epic.book.chapter.verse.pāda`) with a mapping layer for each source.

## 3. Source catalogue

Status: **Checked** = the agent read it in a browser or by header; **Not verified** = could not be accessed or confirmed.

### 3.1 Smith's Critical Edition files (primary candidate): Checked

- Pages: https://bombay.indology.info/ (home), https://bombay.indology.info/mahabharata/welcome.html, https://bombay.indology.info/mahabharata/statement.html, https://bombay.indology.info/mahabharata/apps.html
- Edition: BORI Critical Edition (1933–66), Tokunaga → Smith's revision with a BORI team (named in the README: Indu Deshpande, Kirti Sharad Thakar, Pradnya Anant Rayrikar, Samita Vasant Shinde, Shilpa Mulay). Copyright: BORI (see 2.3).
- Access: plain HTTP pages and .txt files. No login, no forms, no registration seen. `robots.txt` returned 200 (34 bytes; content not read). Directory listings (`/text/`, `/text/UD/`) return 403. No zip of everything (`MBh.zip` returns 404).
- Main text, one file per parvan, in three encodings, pattern: `https://bombay.indology.info/mahabharata/text/{UD|UR|ASCII}/MBh{00..18}.txt` (UD = Unicode Devanagari, UR = Unicode Roman ISO 15919, ASCII = Harvard-Kyoto). `MBh00.txt` is the README. `MBh19.txt` (Harivaṃśa) returns 404.
- Supplements (star passages and Appendix I passages): `https://bombay.indology.info/mahabharata/apps/{UD|UR|ASCII}/Supp{00..18}.txt` (`Supp00.txt` is the README).

| Parvan file | UD bytes | In-file "Last updated" |
|---|---|---|
| 00 README | 30,241 | Fri Oct 30 2026 |
| 01 Ādi | 1,889,070 | Thu Aug 22 2026 (weekday mismatch) |
| 02 Sabhā | 621,406 | Wed Apr 19 2006 |
| 03 Āraṇyaka | 2,708,168 | Mon Apr 11 2022 |
| 04 Virāṭa | 481,846 | Thu Dec 1 2011 |
| 05 Udyoga | 1,608,869 | Tue Jan 23 2024 |
| 06 Bhīṣma | 1,386,518 | Mon Jul 26 2021 |
| 07 Droṇa | 2,077,487 | Tue Sep 22 2026 |
| 08 Karṇa | 1,047,102 | Mon Jul 29 2019 |
| 09 Śalya | 855,770 | Tue Jun 23 2020 |
| 10 Sauptika | 198,661 | Fri Oct 30 2026 |
| 11 Strī | 184,237 | Mon Apr 17 2017 |
| 12 Śānti | 3,371,191 | Wed Jun 16 2021 |
| 13 Anuśāsana | 1,703,312 | Mon Jul 29 2019 |
| 14 Āśvamedhika | 714,272 | Sun Apr 07 2024 |
| 15 Āśramavāsika | 269,676 | Tue May 15 2007 |
| 16 Mausala | 70,998 | Tue May 15 2007 |
| 17 Mahāprasthānika | 28,265 | Thu Sep 27 2007 |
| 18 Svargārohaṇa | 49,636 | Mon Jul 23 2007 |

  The 18 parvan files total roughly 19.3 MB; each is under 3.4 MB. UR files are about 55% of the UD size and ASCII about 47% (e.g. 01: UR 1,048,647, ASCII 882,839 bytes).
- Supplement UD sizes in bytes: Supp00 19,649; 01 1,386,514; 02 677,003; 03 634,512; 04 776,699; 05 256,030; 06 228,086; 07 715,690; 08 613,880; 09 141,165; 10 23,707; 11 34,197; 12 872,261; 13 1,547,907; 14 505,449; 15 26,765; 16 19,363; 17 5,366; 18 33,208. Supplement dates: Supp00 Sat Oct 31 2026; 01 and 12 Fri Feb 14 2014; 04 Tue Jan 23 2024; 07 Mon Jul 23 2007; all others Tue Mar 13 2001. (UR sizes were read for 00–12 only; ASCII supplement sizes not verified.)
- **Format (verified on `MBh01.txt`, 1.9 MB, and the README):**
  - UTF-8, **no BOM**, **CR/LF** line endings (15,791 CR characters in 15,792 split lines). Convert to LF before grep.
  - Header: 6 comment lines starting with `%`: title, "Last updated", "Encoding", copyright line (BORI, Pune, India, 1999), then a lone `%`.
  - Every text line starts with a 9-character ID: 2-digit parvan + 3-digit adhyāya + 3-digit verse + 1 pāda letter, then one space, then the text. Examples of the pattern only: `01001000a`, `01001008c`.
  - Triṣṭubh or longer metres: the two pādas on a line are separated by a semicolon (948 semicolons in MBh01). Ordinary anuṣṭubh lines: two half-lines on one line with a plain space.
  - Prose: the final ID letter is capitalised (A–H seen in MBh01: A 240, B 179, C 88, D 39, E 18, F 10, G 5, H 2).
  - Header/speaker lines such as "janamejaya uvāca": the final ID character is replaced by a space (859 in MBh01).
  - Verse 000 holds the opening invocation. MBh01 starts at `01001000a`, ends at `01225019c`, 15,792 lines (last is empty).
  - Lowercase letters seen in MBh01: a (6,957), c (6,956), e (432). Whether other parvans use more letters (g, i…) was not verified.
  - Characters in MBh01: Devanagari block plus ASCII; avagraha ऽ 1,349 times, candrabindu 25, **no ZWJ/ZWNJ**.
  - The README gives `06023001a` as the opening line of the Bhagavadgītā, a concrete check ID.
- **Supplement format (README, plus the first 28 lines of Supp01):** per parvan, (a) all "star passages" cited in the critical apparatus (short fragments attested in manuscripts but not accepted into the text) and (b) all "Appendix I" passages. The apparatus introducing each passage is reproduced as comment lines beginning with `%`, in Roman transliteration with `|` and `*` characters. IDs: star passages like `01*2345_67`; Appendix I like `01_234_5678`; unnumbered lines (speaker lines, "Colophon") use `=` instead of `_`. In Book 1 triṣṭubh verses are two pādas per line separated by ";"; in all other parvans one pāda per line. Unlike the main text, **supplements are reproduced exactly as printed** (no typo corrections; the notes list suspected misprints). Typed by a separate team (Kirti Sameer Kulkarni, Mukta Lalit, Pradnya Anant Rayrikar, Shilpa Mulay, Suvarna Rajarshi, Swati Choukar), also in duplicate. The ASCII supplement cannot reproduce accents in the apparatus.
- **Not verified:** the content of the UR and ASCII parvan files (sizes only), whether any parvan other than 01 differs in format, whether the text matches the printed CE beyond the README, any permission process with BORI.

### 3.2 Sanskrit Documents mirror, BORI Critical Edition: Checked

- Pages: https://sanskritdocuments.org/mirrors/mahabharata/ (index), https://sanskritdocuments.org/mirrors/mahabharata/mahabharata-bori.html (four accordion groups, 18 files each), https://sanskritdocuments.org/mirrors/mahabharata/MahabharataResources.html
- Lineage: Smith's 1998 CSX files converted to Devanagari in 1998, updated to Unicode Devanagari and ITRANS in 2013 ("Last update on Vijayadashami 2013"; "Links updated on Feb 15, 2017"; file headers: "Latest update: September 16, 2013"). **It predates Smith's later corrections.** The page says registration is needed for the latest files, appendix and star passages, which contradicts Smith's site, where no registration was seen.
- Files (base `https://sanskritdocuments.org/mirrors/mahabharata/`):
  - Unicode Devanagari HTML: `unic/mbh01_sa.html` … `unic/mbh18_sa.html` (sizes known only for 16–18: 21,945; 9,812; 15,603 bytes).
  - Devanagari PDF: `pdf/mbh-01.pdf` … `pdf/mbh-18.pdf` (e.g. 01: 1,673,462; 03: 2,378,411; 12: 2,928,380; 17: 127,610 bytes).
  - ITRANS text: `txt/mbh01.itx` … `txt/mbh18.itx` (e.g. 01: 828,170; 12: 1,470,049 bytes).
  - Legacy xdvng-font HTML: `htm/01.htm` … `htm/18.htm` (not Unicode).
  - **No plain UTF-8 Devanagari .txt file is offered.**
- Format of `unic/mbh16_sa.html` (read in full): plain Devanagari lines; a "|" between half-lines and `||N||` at verse end with Devanagari numerals; adhyāya numbers on separate lines; speaker lines end with "||" and have no verse number; triṣṭubh semicolons kept; short section titles that are **not** in Smith's text (origin unstated). Footer: "Mahabharata Critical Edition Only for Personal Studies; Encoding: ISCII" (stale: the output is UTF-8); "Proofread by: Team at BORI, Tokunaga"; send corrections to sanskrit at cheerful dot com.
- PDF text layer (checked on `pdf/mbh-17.pdf`, 17 pages, by decompressing its streams): embedded TrueType subset font "Sanskrit2003", 2 ToUnicode maps, no images. **A real text layer exists, but copy-paste quality was not tested** (conjunct mapping often breaks).
- Verse-number check against Smith (parvan 16 only): the highest markers match in every chapter, but in chapter 2 the marker for verse 12 is missing (the line appears unnumbered before verse 13). Several markers repeat (3.4, 5.5/7/15/20, 7.3/14, 8.32/34), probably the CE's own double-numbered lines (unconfirmed).
- Other links on the BORI page: https://bombay.indology.info/mahabharata/history.html, `ftp://ccftp.kyoto-su.ac.jp/pub/doc/sanskrit/mahabharata/` (Tokunaga's original encoding; not tested), https://www.bori.ac.in/mahabharata_project.html, Sukthankar's Prolegomena vol. 1 on GRETIL (https://gretil.sub.uni-goettingen.de/gretil_elib/Suk933__Sukthankar_ProlegomenaMBh1.pdf, about 12 MB).

### 3.3 Southern (Kumbakonam) text, SARIT-based: Checked

- Sanskrit Documents page: https://sanskritdocuments.org/mirrors/mahabharata/mahabharata-sarit.html. Files (base `…/mahabharata/mbhK/`): Devanagari HTML `mahabharata-k-01-sa.html` … `-18-sa.html`; ITRANS HTML `mahabharata-k-NN-itx.html`; ITRANS text `txt/mbhK01.itx` … `mbhK18.itx` (e.g. 01: 1,616,747; 12: 2,384,520; 15: 49,024; 16: 166,917 bytes); Devanagari PDF `pdf/mbhK01.pdf` … (e.g. 01: 3,996,444; 12: 5,695,279 bytes); an Indic-scripts page `mbhKotherscripts.html` (not opened). The `.itx` files contain a LaTeX preamble and `%` comments (not clean text).
- Edition and production (as stated): Kumbhaghonam edition, T. R. Krishnacharya and T. R. Vyasacharya, Nirnayasagar Press, Bombay, 1906–1910 in the XML/INDOLOGY post (1906–1914 on Sanskrit Documents; 1906 and 1914 on the Resources page). E-text by Prof. Shrinivasa Varakhedi and team (K. V. Ramakrishnamacharyulu, Amba Kulakarni, Prahladachar, MSP Bangalore); Dominik Wujastyk converted to UTF-8 IAST; Patrick McAllister merged to one XML for SARIT in 2012 ("we still have some tweaking to do"). The ITRANS header leaves "Proofread by" blank and says "prepared by volunteers… for personal study and research… not to be copied or reposted… without permission". **No proofreading statement beyond that.**
- **The SARIT XML (the open-licensed source):**
  - GitHub: https://github.com/sarit/SARIT-corpus/blob/master/mahabharata-devanagari.xml; raw: https://raw.githubusercontent.com/sarit/SARIT-corpus/master/mahabharata-devanagari.xml; **38,593,329 bytes** (39.3 MB on Sanskrit Documents). An older repo, https://github.com/paddymcall/SARIT, is named in the 2012 post. The repo also has a `transliterated` folder (not opened).
  - The SARIT host itself (http://sarit.indology.info/downloads/mahabharata-devanagari.xml) returned **502** and was not verified.
  - **Licence: CC BY-SA 3.0** (stated in the INDOLOGY post and repeated in the XML's teiHeader, "2012-2016", idno "2013-03-05"). The only source in this report with a clear open licence. The printed Kumbakonam edition's own copyright was not examined.
  - Format (first 60 KB read): TEI P5, UTF-8, `xml:lang="sa-Deva"`, `<TEI xml:id="sarit__mahābhārata">`. Body: `<div xml:id="ādiparva" n="01">` → `<div n="1" xml:id="ādiparva__adhyāya_001">` with `<head>`, a `<p rend="topic">` summary, then verses as `<lg xml:id="adi-1-1-1" type="anuṣṭubh">` with `<l>` for each half (optionally `<seg n="a">`). ID pattern: parva abbreviation-adhyāya-verse (invocation is verse 0). Dandas "।" "॥" present, with the verse number printed in the text and in the ID. Some half-lines have parenthesised fragments (possible variant readings; not verified).
  - Coverage: all 18 parvas on Sanskrit Documents; not parsed for all 18 divs.
- Hosted separately: Manipal also offers the Kumbhakonam text (view-only; see 3.4).

### 3.4 Manipal (MAHE) Mahābhārata reader: Checked (browser)

- https://mahabharata.manipal.edu/#/ (home), `#/ereader`, `#/search`. A single-page app.
- Editions (home page, with verse counts): **BORI 73,797; Kumbhakonam 96,635; Sastri-Vavilla 95,286; Tatparyanirnaya 5,180**. Describes "an error-free* 'gold data'" (the asterisk has no visible footnote). Dropdown values: BORI (BR), KUMBHAKONAM (KK), SASTRI VAVILLA (SV).
- Stated sources: BORI: Tokunaga keyed it, "later revised by Prof John Dargavel Smith"; Hellwig's morphologically analysed corpus is mentioned. Which Smith version or what changes Manipal made is not stated.
- Navigation: Source → Parva (01–18) → Chapter (3-digit; list fills in after 1–3 seconds) → SUBMIT. Options: Flexi / Normal mode, AnvayaH / Sandhi / Samasa checkboxes (not exercised). Chapter counts seen: BORI 16 = 9; KK 1 = 260; KK 15 = 41; KK 16 = 9; KK 17 = 3; SV 1 = 216.
- Display (BORI 16.2): each verse is a card labelled with a 3-digit Latin numeral and "||", speaker lines as the first line of a card, text lines ending in "॥". 20 verse cards, matching Smith's 20 distinct verses for 16.2 (including verse 12 as its own card). The Devanagari is ordinary DOM text (selectable). Numbering is chapter-then-verse, no parvan in the label.
- Search: `#/search` ("Please use Devanagari (Unicode) for input"); not run. Menu: eReader, Search, Concordance, MBTN eReader, MBTN Search, Grammar Analysis, Lecture Series.
- **No download, export or API seen.** Network requests could not be listed, so an underlying JSON endpoint is neither confirmed nor ruled out. **No terms of use found**; footer "©2018-2020 Manipal Academy of Higher Education". Even a scholar on the INDOLOGY list had trouble finding where to click (https://list.indology.info/pipermail/indology/2024-March/058934.html).
- Use: a cross-check display, not a data source.

### 3.5 GRETIL: Mahābhārata and Harivaṃśa: Checked

- Index: https://gretil.sub.uni-goettingen.de/gretil.html (anchors `#MBh`, `#HV`).
- **Mahābhārata:** "input by Muneo Tokunaga, revised version by John Smith". HTML pages `gretil/1_sanskr/2_epic/mbh/mbh_01_u.htm` … `mbh_18_u.htm`; zip https://gretil.sub.uni-goettingen.de/gretil/1_sanskr/2_epic/mbh/mbh1-18u.zip (**5,050,952 bytes, Last-Modified 2 Oct 2003, not downloaded**). Directory listing returns 403.
  - **Script: Roman IAST with diacritics (UTF-8); zero Devanagari.** Anusvāra is "ṃ" (Smith's UR files use "ṁ").
  - Header (mbh_16_u.htm): "Electronic text (C) Bhandarkar Oriental Research Institute, Pune, India, 1999 … On the basis of the text entered by Muneo Tokunaga et al., revised by John Smith … FOR REFERENCE PURPOSES ONLY! COPYRIGHT AND TERMS OF USAGE AS FOR SOURCE FILE." A **2003 snapshot**, so it lacks Smith's later corrections (his Mausala file was last updated 2007, others up to 2026). One line compared (16.9.36c) was identical apart from ṃ/ṁ; the full text was not diffed.
  - ID format: `16,009.036c <text>`; header lines like `16,001.001 vaiśaṃpāyana uvāca`. **Unlike Smith, triṣṭubh pādas are split over separate lines** (suffixes a–f; in parvan 16: a 275, b 22, c 276, d 109, e 9, f 3, space 15, "*" 4, versus Smith's a/c/e = 273/272/9 plus 15 header lines). Whether the extra a/c lines and the four "*" lines are real differences or GRETIL additions is not verified.
  - Related entries on the index: Hans Ruelius's "The Mahabharata Online" prototype, Tokunaga's metrically processed text (Kyoto server), Tātparyanirṇaya, Nārāyaṇīya.
- **Harivaṃśa (verified):** constituted text with star passages:
  - TEI XML: https://gretil.sub.uni-goettingen.de/gretil/corpustei/sa_harivaMza.xml
  - HTML: https://gretil.sub.uni-goettingen.de/gretil/corpustei/transformations/html/sa_harivaMza.htm
  - Plain text: https://gretil.sub.uni-goettingen.de/gretil/corpustei/transformations/plaintext/sa_harivaMza.txt
  - Appendix I: `sa_harivaMza-app1.xml`, `.htm`, `.txt` in the same locations. Cumulative pāda index: https://gretil.sub.uni-goettingen.de/gretil/1_sanskr/2_epic/mbh/ext/hv_cumiu.htm
  - All four checked files: Last-Modified Thu, 10 Sep 2020. The plain text is 873,845 characters, 19,771 lines. Header: "Harivaṃśa constituted text with star passages", "Date of this version: 2020-07-31", "Source: Parashuram Lakshman Vaidya, Poona: BORI 1969" (**Vaidya's critical edition, confirmed**), licence **CC BY-NC-SA 4.0**.
  - Script: Roman IAST. Format: one pāda per line; verse end carries an ID like `// HV_1.1` (invocation is `HV_0.0`); "|" and "//" are the dandas; a header key describes star passages `*HV_nn.nn*nn`, header markers `[h: … :h]` and commentary `[k: … :k]`. Input credits: 22 contributors (Agarwala, Bélanger, Bisschop, Brinkhaus, Brockington, De Clercq, Griffiths and others). The TEI XML was HEAD-checked only.

### 3.6 The Sanskrit Library (TEI XML): Checked (catalogue pages only)

- https://sanskritlibrary.org/catalogsText/titus/mbh/mbh01.html through `mbh18.html` (all 18 return 200). They are **catalogue/metadata pages, not texts**: "First XML edition", Peter M. Scharf (editor), Matthias H. Ahlborn (XML markup), version 0.1, Providence, RI, 2010; **CC BY-NC-SA 3.0**. Sources named: TITUS (Jost Gippert, Frankfurt, 2008) and Tokunaga's text (completed 14 Nov 1991, first revised version V1: 16 Sep 1994). No mention of Smith's revision.
- **No link to a text or XML file was found.** `downloads.html` lists software, not texts; `textsList.html` does not list the Mahābhārata. A "Registration" link exists (not followed). The format, script and IDs of the actual XML are not verified. Lineage is older than Smith's, so expect split compounds.

### 3.7 Zürich Harivaṃśa: Checked (partly)

- Text archive: https://www.aoi.uzh.ch/en/indologie/projects/textarchive.html (the old `…/indologie/textarchive.html` URL returns 404). Edition: Vaidya, 2 vols., BORI, 1969–71.
- Downloads: `Harivamsha.zip` (987 KB, measured 1,011,704 bytes) at `…/dam/jcr:00000000-7972-a5f3-ffff-ffffe1e9b68d/Harivamsha.zip`, containing `hvtxt0707.txt` (1,320,173 bytes, the constituted text), `hvapp0707.txt` (1,933,010 bytes, appendices) and `HVproject070704.txt` (17,473 bytes, project note). A French-looking translation zip (`Harivamsha_fr.zip`) was not opened. The description PDF (https://www.aoi.uzh.ch/dam/jcr:00000000-7972-a5f3-ffff-ffffa06a8bf1/Beschreibung.pdf) could not be read.
- Conditions (project note): done "with the explicit permission of the Executive Board of the BORI (Resolution 5/19.05.2000)"; "The copyright of the constituted text of the HV lies with the BORI, including commercial use of the transliteration"; contributors pledged research-oriented use only. Version of 30 June 2007 (previous version 5 Sep 2005). Collated by Peter Schreiner.
- Format: Roman transliteration "as printed", sandhi and compound mark-up deliberately postponed; the project title uses a Velthuis-style code. **ID format and line structure not verified** (the output was blocked).
- GRETIL's 2020 TEI (3.5) is a conversion of this material.

### 3.8 Mahabharata Resources and scans: Checked (partly)

- **Mahabharata Resources:** the live site https://mahabharata-resources.org/ gave a **certificate error** (not clicked through); the agent used a WebFetch summary plus the identical page on Sanskrit Documents (`MahabharataResources.html`). Treat the live-site details as second-hand. It lists:
  - Bhavadipa commentary of Nīlakaṇṭha, Gopal Narayan & Co., Bombay, 1901: six Internet Archive PDFs (parvas 1–2, 3–4, 5–6, 7–9, 10–12, 13–18); vulgate (northern) text.
  - Kumbakonam scans (introductory volume at https://www.dvaipayana.net/mbh-kumbakonam-vol1.pdf, 48 MB; Virata at `https://www.dvaipayana.net/books/mbh-kumbakonam-virata.pdf`, 58 MB; the rest of Vana at `…/books/mbh-kumbakonam-vanaparva-rest.pdf`; adhyāya counts at `…/books/kumbakona-shlokasamkhya.pdf`), with adhyāya and page counts per parvan.
  - Sastri (Madras, Vavilla Ramaswamy Sastrulu, 1931–33) scans from the Digital Library of India: 18 files (not opened).
  - A Harivaṃśa section: Kinjawadekar/Chitrashala 1936 ITRANS text (K. S. Ramachandran and Gilles Schaufelberger), translations, scanned Harivaṃśa with Nīlakaṇṭha (not opened).
  - The only searchable text offered is the CE mirror and the Harivaṃśa ITRANS; the rest are scans.
- **Internet Archive, Kumbakonam:** https://archive.org/details/MahabharataKumbakonam (uploaded 2017-10-20; not access-restricted; uploader's CC0 mark): 19 PDFs, sizes in MB: V01 Adi 100; V02 Sabha 62; V03 Vana Part I 177; Part II 4; V04 Virata 58; V05 Udyoga 106; V06 Bhisma 82; V07 Drona 144; V08 Karna 78; V09 Salya 52; V10 Sauptika 13; V11 Stri 13; V12 Santi 238; V13 Anusasana 170; V14 Asvamedha 67; V15 Asramavasika 18; V16 Mausala 6; V17 Mahaprasthanika 4; V18 Svargarohana 6. Each has OCR text (`_djvu.txt`, 0–3 MB) and a text-layer PDF. Complete for all 18 parvas on the face of it; **Devanagari OCR quality was not checked**.
- **Internet Archive, BORI Critical Edition:** search `creator:"Bhandarkar Oriental Research Institute, Poona"` (https://archive.org/search?query=creator%3A%22Bhandarkar+Oriental+Research+Institute%2C+Poona%22), 45 results, about 35 of them CE volumes or fascicles (the rest are unrelated BORI publications). Parvan-level titles seen: Ādi (2), Sabhā (2), Āraṇyaka (4+), Virāṭa (2), Udyoga (Parts 1 and 2), Bhīṣma (fascicles 15 and 16), Droṇa (4+, one with "pages missing" in its identifier), Karṇa (2), Śalya (3), Sauptika/Strī (2), Śānti (7+), Anuśāsana (2), Āśramavāsika (1). **Nothing seen for Āśvamedhika, Mausala, Mahāprasthānika or Svargārohaṇa** under this creator string (other uploads may exist under other creators; not searched). Three items opened via the /metadata endpoint: not access-restricted, CC0 uploader mark (not a statement by BORI; the printed CE's copyright was not examined), OCR text and PDF present. The other ~30 were not checked. Per-fascicle completeness is not verified.
- **HathiTrust:** https://catalog.hathitrust.org/Record/006792092 was blocked by a bot check in the browser; a page-reader summary gave the catalogue entry ("<19> v. in <22>") but the **viewability section was empty**. Per-volume access is not verified.
- **Source Library:** https://sourcelibrary.org/collections/mahabharata-bori now returns **404** (a search result still lists it).
- **Sanskrit Documents scan page** `…/mbhK/mbhKscannedbooks.html` links to `asi.nic.in/asi_books/9002.pdf` … `9018.pdf` (Adi 98 Mb, Sabha 61, Vana "incomplete" 169, Udyoga 103.3, Bhishma 80, Drona 141, Karna 76, Shalya 51, Sauptika 13, Stri 13, Shanti 232, Anushasana 166, Ashvamedhika 65, Ashramavasika 17.5, Mausala 6.3, Mahaprasthanika 3.6, Svargarohana 6.3 as stated). **Not requested or tested.** The page warns to use them sparingly. A 2020 INDOLOGY post says the ASI's Bhavadipa scans (`asi.nic.in/asi_books/8995.pdf`–`9000.pdf`) were reportedly removed.

### 3.9 Aggregators and derived datasets (avoid as primary text): Checked

| Source | What it is | Concerns |
|---|---|---|
| https://vedapath.app/en/mahabharata-bori | English-language reader ("Read, Listen & Ask"). Claims 18 parvas, 1,995 chapters, 73,791 verses (Manipal says 73,797), Devanagari with dandas (74 on one sample page), 31 translation languages. Sauptika ch. 1 shows 66 verses. | No export or download. **Terms of Service (https://vedapath.app/pages/terms.html) grant a limited personal licence and bar copying, derivative works and commercial use.** No source or licence for its Sanskrit text found. |
| https://github.com/bhavykhatri/DharmicData | `Mahabharata/mahabharata_book_1.json` … `_18.json` (keys book, chapter, shloka, text; the top README names "Sacred Texts Mahabharata" as source, about 100,000 verses, so likely a vulgate-type text; source file not examined) and a `Critical Edition` folder with `MBh01.json` … `MBh18.json` (e.g. MBh01 4,797,975; MBh02 1,574,577; MBh03 6,859,112 bytes), `MBh18UR.json`, `chapters`, `speakers`, readme. | The CE readme says it is the BORI CE, keys look like `01234567c` (Smith's scheme), and claims about 85,000 verses / 1,744,295 lines, **inconsistent with the roughly 73,800 verses reported elsewhere**. `MBh17.json` has 234 entries, equal to Smith's 234 ID lines, with no dandas. **No source or Smith/BORI credit** in the part read. Repo licence ODbL, which cannot grant rights over BORI's copyright. |

## 4. Reported size figures (not reconciled)

| Figure | Source |
|---|---|
| BORI CE: 73,797 verses | Manipal home page |
| BORI CE: 1,995 chapters, 73,791 verses | Vedapath |
| BORI CE: "about 85,000 verses, 17,44,295 lines" | DharmicData readme (looks unreliable) |
| Kumbhakonam: 96,635 verses; Sastri-Vavilla: 95,286; Tātparyanirṇaya: 5,180 | Manipal home page |
| Kumbhakonam: parva 1 = 260 chapters, parva 15 = 41, parva 16 = 9, parva 17 = 3; Sastri-Vavilla parva 1 = 216; BORI parva 16 = 9 chapters (16.2 has 20 verses) | Manipal e-reader |
| Vulgate: "approximately 1,00,000" verses | DharmicData top README |
| MBh01: 15,792 lines, `01001000a` to `01225019c`; MBh17: 234 ID lines | Smith's files / DharmicData |
| Harivaṃśa (GRETIL plain text): 873,845 characters, 19,771 lines | GRETIL |

These differ by edition and by how verses are counted. Compute your own counts from the downloaded files and compare them with the printed edition's contents before treating any figure as correct.

## 5. Proposed pipeline: one unified, cross-checked text

Principle (same as the Rāmāyaṇa): **do not majority-vote**. Sources that share a lineage agree because they copy the same typing. Weight sources by independence and settle disputes with scans of the printed edition. Keep the **Critical Edition and the Southern text as two separate layers**; do not merge them into one text.

1. **Define the output schema** (shared with the Rāmāyaṇa project): `id`, `epic`, `book` (parvan / kāṇḍa), `chapter`, `verse`, `pada`, `devanagari`, `tradition` (CE / Southern / HV), `source`, `flags`, `review_status`. Write a mapping from each source's native ID (Smith `PPAAAVVVp`; Rāmāyaṇa `KSSSVVVp`; GRETIL `16,009.036c`; SARIT `adi-1-1-1`; HV `HV_1.1`) to the common ID.
2. **Base CE text:** Smith's UD files. Parse the `%` header; the 9-character IDs; semicolon-separated triṣṭubh pādas; prose lines (capital letter); header/speaker lines (blank last ID character); verse 000 invocations. Normalise CRLF→LF and Unicode NFC. Check the file's in-file "Last updated" date against welcome.html for newer versions.
3. **Supplements:** parse `Supp01..18.txt` as a separate layer (IDs `01*2345_67`, `01_234_5678`, `=` for unnumbered lines; `%` apparatus comment lines). They are as printed, so flag suspected misprints from the notes instead of correcting them silently.
4. **Generate danda marks and verse numbers from the IDs:** for anuṣṭubh `a`/`c` lines, add । after the first half-line and ॥ after the second; for triṣṭubh lines (";" separators) follow the verse boundary from the ID; for speaker/header lines add ॥ as the other mirrors do; leave prose without dandas. **Validate the generated punctuation structure against the Manipal reader and the Sanskrit Documents HTML**, which print dandas and verse numbers, as a structure check only, not as text witnesses.
5. **Account for the README's deliberate departures** (about 70 corrections of printed errors, single-"t" in छत्र/सत्र/पत्र, the avagraha rules, single-word forms like किंचित्) when comparing with any scan or printed text. Treat them as expected differences.
6. **Witnesses for cross-checking the CE:**
   - Same lineage, older: Sanskrit Documents Devanagari (2013 conversion of the 1998 text), GRETIL Roman (2003 snapshot; convert Smith's UD to IAST or compare in Roman; mind ṃ/ṁ and the pāda-per-line difference). Differences show corrections Smith has made since; they are not independent evidence.
   - Display-only: Manipal reader (copy chapters by hand for spot checks; no export).
   - Independent ground truth: Internet Archive CE scans (about 35 items, free to view, OCR on the three sampled; check OCR quality first), plus the printed volumes.
7. **Automatic validators:** meter check (anuṣṭubh 8 syllables per pāda, triṣṭubh 11; Smith's site links meter-analysis tools); dictionary/morphology check for unknown tokens; structural checks (gaps in verse numbering, chapter and verse counts against Manipal's per-chapter counts, e.g. parvan 16 = 9 chapters and 16.2 = 20 verses; total against about 73,800); character lint (no ZWJ/ZWNJ expected).
8. **Southern text layer:** parse the SARIT TEI XML (`lg` / `l` / `seg`, IDs like `adi-1-1-1`) from GitHub; compare parvans 15 and 16 against the Sanskrit Documents derivatives to find where the swap originates; align to the CE **by parvan and adhyāya** (use Manipal's chapter counts), then by text similarity, **not by verse number**. Keep CC BY-SA 3.0 attribution and share-alike obligations in mind.
9. **Harivaṃśa layer:** GRETIL's Vaidya text (Roman IAST, `// HV_n.m` IDs, `*HV_nn.nn*nn` star passages, Appendix I) is the only source with usable structure. If Devanagari is needed, transliterate it (IAST → Devanagari) and keep the CC BY-NC-SA 4.0 non-commercial condition and BORI's copyright in the app's licence notes. Cross-check with the Zürich zip (2007 original).
10. **Resolve disputes:** accept a correction only when scans of the printed edition or an independent witness support it; otherwise queue the line for human review. Keep a versioned corrections file (id, old, new, reason, evidence), and a licence/attribution table per source.
11. **Publish** as JSONL or SQLite with provenance on every line, separate layers for CE, supplements, Southern and Harivaṃśa, and a "do not ship until BORI permission is confirmed" flag in the build.

## 6. Open questions (ask with AskUserQuestion; don't assume)

- Has BORI's permission been requested or granted for using Smith's text in the app? Is the app internal-only or will it be shared?
- Should the app show the Critical Edition only, or also the Southern text? How should the two be linked (parvan + adhyāya, then text similarity)?
- Should supplement passages (star passages, Appendix I) be included, and how should they be displayed?
- How should dandas and verse numbers be generated for triṣṭubh lines and speaker lines (Smith's files have none)?
- Harivaṃśa: Roman only (from GRETIL), or transliterated to Devanagari? The licence is CC BY-NC-SA 4.0.
- Do they have access to the printed BORI volumes or good scans for the last four parvans, which weren't found under the BORI creator name?
- Is a northern vulgate (Nīlakaṇṭha/Bombay) text required, given that only scans were found?
- Should the Rāmāyaṇa and Mahābhārata share one ID scheme and database?

## 7. Caveats on this research

- The agent used Claude in Chrome because the built-in browser pane was not available. No registration, logins or form entry. Only small files were read: Smith's README, `MBh01.txt` (analysed in memory), a 6 KB range of `Supp01.txt`, the Zürich project note, and file headers.
- Not accessed or not verified: mahabharata-resources.org (certificate error; second-hand copies used); HathiTrust (bot check); the live SARIT host (502); Source Library (404); the Zürich description PDF (unreadable) and the ID format inside `hvtxt0707.txt`; the GRETIL zip (5.05 MB, left alone); the ASI links, Sastri-Vavilla scans and the Sanskrit Documents "Indic scripts" page; the Sanskrit Library's registration terms; whether the Sanskrit Documents PDFs copy out as correct Devanagari; any full diff of Manipal, GRETIL or Sanskrit Documents text against Smith's (only one chapter or line checked); full Internet Archive completeness and OCR quality.
- Counts and figures in section 4 are inconsistent across sources and not confirmed for the BORI text.
- The verse-numbering check against Smith covered parvan 16 only.

## 8. Suggested first prompt for Claude Code

> Read this file. Ask me the open questions in section 6 using AskUserQuestion, including whether BORI has given permission. Then download Smith's `MBh01..18.txt` and `Supp01..18.txt` Devanagari files and the SARIT Southern XML on my machine, write the ID parser, generate the danda marks from the IDs, and produce a report of flagged lines (meter, dictionary, structure checks, and the parvan 15/16 swap) before writing any unified text. Use the same schema as the Rāmāyaṇa project. Don't assume anything I haven't said, and tell me what to review by hand.