# Born-digital PDFs in practice: the AMČR samples

**In short:** 15 AMČR excavation reports (2,514 pages) were run through the converter and its two stages, twice, in
October 2026. Most are assembled documents, so each page is routed on its own: 1,981 pages carry a usable text
layer and 533 do not. The runs exposed text defects, now fixed in the light engine, and a few layouts still read
badly. For a user: expect some pages to go to the ATR, and plan memory for large uploads. It gives no accuracy
figure. The runs used release 1.x, which wrote the record and routed pages with `/describe`, now parked; the
defects and layouts they showed hold for docproc.

What 15 AMČR excavation reports showed about the collection, and what the converter does about it.

Issue [#5](https://github.com/ufal/atrium-digital-convert/issues/5) ran 15 excavation reports from AMČR through
every stage on the cluster, twice (2026-10-09 and 2026-10-14). The reports come from ARÚP and ARÚB and date from
2008 to 2022. They range from 2.1 to 156 MB and from 34 to 529 pages (2,514 pages and 525 MB in all). They show
the following about the collection, and the converter handles each point as stated:

* **Most are assembled documents.** Text written in Word was exported, then combined in Acrobat with scanned or
  drawn parts: plans, photographs, forms, older reports. 10 of the 15 are mixed, so routing is per page, never
  per document. Of the 2,514 pages:
  * 1,981 carry a usable text layer (`digital`);
  * 533 do not. page-classification calls 434 of them photographs or drawings (`route: none`, nothing to read)
    and 99 text or tables (`ocr`);
  * two documents carry a prior OCR layer on some pages (Acrobat Paper Capture, PDFTron), under
    `OCR_LAYER_DOCUMENT_SHARE`. Those pages are `ocr` and the document is converted;
  * one has 23 pages that draw only vector paths (plans, or text drawn as curves): `none`.
* **What born-digital text does to words**, all fixed in the light engine (`digital_pdf.py`):
  * Acrobat Distiller sets the Czech letters outside WinAnsi (ě č ř ů ň ť ď) in a second subset of the font.
    Words were split at each of them ("Ji č ín"), which affected nearly 24,000 letters. After the fix, 484
    remained, and 432 of those were the vertical headers below, which are now read correctly too;
  * small capitals are a full-size capital and smaller capitals: "O BRÁZEK" (212 times in one report),
    "T ABULKA", "N EGATIV". They now read as one word ("OBRÁZEK"). Real spaces ("P VI") stay;
  * table headers set vertically were read one letter per line (432 lines on 77 pages of one report). A run of
    characters on a 90° baseline is now one line, read in its direction;
  * headings were judged against a body size that table cells set, so in table-heavy reports every paragraph
    was a heading (1,927 of 30,938 lines in one report; Docling finds 192). Now only the body text of `digital`
    pages counts.
* **Glyphs without a Unicode mapping.** A font without /ToUnicode gives pdfminer no character. Each such glyph
  is now U+FFFD (it was the text `(cid:N)`). A line over 15 % of them is `Garbage` and its page `garbled` (18
  pages). One report loses every ř, ě, č and ů this way on the rest of its pages. In the 1.x runs `/describe`
  sent a page to OCR when at least `ROUTE_DAMAGED_WORD_SHARE` (5 %) of the words of its body text were damaged
  (29 pages, a median of 19 % of their words), and the record flagged such pages itself. Docling recovers none
  of them. From v2 (#9, point 3) such a page stayed `digital`, its lines (each under 15 %, so without a decode
  flag) left to ocr-postprocess's scoring. Since 2.1.0-beta (Dana's review, 12-08: only the damaged pages are
  re-read, and a page missing letters is damaged) it is `garbled` and goes to the ATR again when at least
  `LOST_LETTER_WORD_SHARE` (5 %) of its body words lose a letter, two words or more; the page alone.
* **A page number over a scan.** A scanned page that Acrobat numbered has a text layer: the number. The page is
  `none` when its only text is furniture and its images cover at least `FURNITURE_ONLY_IMAGE_COVERAGE` of it (2
  pages: a drawing and a photograph). 36 pages of another report carry a running header over figures covering
  58–64 % of them, and stay `digital`. page-classification calls 30 of them photographs or drawings, and 6
  excavation plans with a legend (`DRAW_L`). The labels of those plans ("Objekt 22") and their title block are
  part of the image. In the 1.x runs `/describe` asked about such pages and sent a type that carries text to OCR,
  so these 6 were re-acquired. `/describe` is parked in v2; page-classification reads the forced pages and the
  pages with `figure` blocks instead (atrium-project#84 decision 4).
* **The quality model and born-digital text.** ocr-postprocess's line-quality model judges running text. On
  born-digital pages its `Trash` lines are table cells, codes, coordinates, photo IDs and table-of-contents
  leaders, whose text is exact. Counted over every line, `ROUTE_TRASH_SHARE` sent 612 of the 1,981 `digital`
  pages to OCR in the 1.x runs; counting prose lines only moved none of them. Since v2.0.0-beta no quality
  verdict routes a page, and the setting is gone: the line categories are ocr-postprocess's (atrium-project#84,
  D18).
* **Section titles in bold at the body size** were body text (one report had 19 headings where Docling finds
  192). A bold body-size line that reads as a title is now a heading, one level below the size-based ones. The
  conditions are 2–100 characters, no trailing comma, semicolon or hyphen, not a list item, at most two bold
  lines in a row, and not the same bold line on three or more pages. The rule stands aside in a document whose
  bold body-size text is over `BOLD_HEADING_MAX_SHARE` (25 %) of its body text, and 0 switches it off.
* **Three more repairs (2026-11-30, synthetic cases; the 15 PDFs to be re-run):**
  * a glyph painted twice or more at one place (a text shadow, fake bold, a glyph painted again where two pieces
    of text meet) was read every time: "HHoossttiivviiccee", "Národní Národní", "ARC CHEOLO GICKÝ". Two characters
    of one text whose boxes overlap by half or more are now one glyph, read from the copy painted last; font and
    colour do not count, distinct places stay distinct ("Rozměry" in three columns). A word painted over itself
    reads as bold. The paradata name the rule (`parameters.overprint`) and count the copies left out
    (`parameters.overprinted_glyphs`);
  * letter-spaced captions and map labels fell apart into one word per letter ("F 1 2 - ř ez R 0 3"). A run of at
    least four one- or two-character words on one baseline, mostly single characters, at least two letters, with
    even gaps, is now joined into its words; a gap 1.5 times the run's median stays a space. Rows of digits,
    initials and the one-letter words of prose stay apart;
  * unruled tables were read column by column. At least three lines with the same three or more segments, aligned
    within half a font size, with short cells (three words on average, or a third of them numbers), are now a
    table, read row by row with its grid like a ruled one.
* **Dana's review of the demo samples (12-08), in 2.1.0-beta** (four small reports of the zip, run locally;
  synthetic fixtures in the tests):
  * one picture saved as several images (5–47 tiles on a page) was that many figures. Images and drawings within
    10 pt of each other are now one picture (`FIGURE_MERGE_GAP_PT`): 5 and 8 tiles become one figure each in one
    report, 25–47 tiles become two or three per page in another;
  * corner logos (0.8–1.3 % of a page) and full-page scans and backgrounds were figures. A picture under 3 % or
    over 90 % of its page is none (`FIGURE_MIN_PAGE_SHARE`, `FIGURE_MAX_PAGE_SHARE`); the small photos of 5–7 %
    stay;
  * plans drawn as vectors had no figure at all. Curves and diagonal lines are drawings now; a drawing sheet's
    frame (two pages of one report, 950–1,560 curves each) is one picture, and the title block above the frame is
    not part of it;
  * the labels inside plans and graphs were text between the paragraphs. They are the picture's text now (12-09,
    below);
  * a shadowed header font doubled its narrow letters ("Hostiivice"). A shadow is now found by the one offset
    every letter shares with it, and letter pairs whose copies overlap are read once; the line is flagged
    `repair:doubled-glyphs`.
* **The 15 PDFs again (12-09 on the cluster, 12-10 here), in 2.1.0-beta.** On 12-09 a line inside a picture was
  kept only when it was long and read as words, and a page holding only a picture kept its three longest lines:
  8,053 lines were left out. motyc (12-09) asked for a rule that is either grounded or simple. Now nothing is left
  out and nothing is chosen by what it says:
  * a line is a picture's text when it lies on one of the picture's own parts: an image where its clipping path
    shows it, a drawing (its strokes within 10 pt of each other, boxed together), a drawing sheet's frame, or the
    picture's own drawn frame (one that holds no other picture). A text object of an embedded drawing (a Form
    XObject) is that drawing's text. The box of pictures merged together is no part, so a caption between two
    photos stays the page's. The picture's text is the figure's `.t0` block in the docproc and sits between
    `FIGURE_TEXT` cues in the Markdown, apart from the page's reading order;
  * over the 2,514 pages, 6,984 lines on 175 pages are pictures' text: 3,500 on drawings, 3,089 in drawing sheets,
    390 on images, 4 in embedded drawings, 1 in a drawn frame. Against the code before, no word is missing and
    11,433 words are back. A plan page's 1,783 labels are all its sheet's text, and a bar chart's 105 its own,
    while their captions stay the page's;
  * a line drawn as a filled rectangle thinner than 1.5 pt is a rule. A table drawn that way had been a picture
    and lost its text (8 pages of one report, 1,091 lines); it is the page's again. An image its text covers a
    quarter of is that text's background (26 images, most of them strips of one report's title pages);
  * images and strokes count where their clipping paths show them: 2,019 images in 10 reports are cut by one, and
    839 strokes are cut and 593 hidden. One report's map captions lay on a cut-off part of the map;
  * a picture repeated at the same place on several pages was furniture. That dropped the photos of photo plates,
    a different photo at each place of a page template: 3,303 left out, and one report counted 15 pictures for
    over 2,200 photos. A repeat is now the same image data or the same strokes at the same place: 500 are left
    out (running logos), and the 15 reports show 3,807 pictures instead of 993;
  * left as they are: title pages drawn over a background image put the volume title on that image, so it is the
    picture's text (4 pages of one report); a picture right at the 3 % floor can fall under it once measured as
    shown (2 pictures); a title block drawn with a logo of its own above a drawing sheet is a picture of its own,
    its text under a quarter of it (1 page); a north arrow outside its map's frame is page text, read as a
    one-letter heading; and the same code reads two tables' cells differently on Python 3.11 (the service's) and
    3.13.
* **Known, not handled:** an unruled table of two columns (it cannot be told from two page columns of short
  lines), footnotes (the light engine finds none in the 15; Docling 0–12 per document), and Docling's own cell
  text, which keeps doubled glyphs.
* **Resources** (2026-10-14, an A40 node; times differ between nodes, memory does not):
  * the light engine takes 3–50 s per document. Its peak is at most 0.7 GB on the command line and 0.8 GB in the
    service (783 MB for a 282-page report; 560 MB for the 156 MB one);
  * memory follows the text a document holds, not its size. Budget about 1 GB plus the upload limit per
    `MAX_CONCURRENT_JOBS` slot. `MAX_UPLOAD_MB` is 250 by default;
  * Docling (the opt-in engine of the time, on the GPU; now on the `research` branch) takes 25–341 s and
    2.2–7.4 GB per document;
  * `/describe` with both stages took up to 276 s: page-classification 135 s on 149 flagged pages, and 202 s on
    all 529 with `classify_pages=all` (since v2.0.0-beta `/describe` calls neither, and the pipeline runs them as
    its own steps).
* **What the stages received.** The compact record `/describe` sent a stage reached 14 MB. page-classification
  also got the whole PDF, and its defaults (10 MB per part, 50 pages per call) need raising for these files when
  the pipeline sends them.
* **For a model.** The Markdown runs up to about 290k tokens at `full` and 150k at `minimal` for a 400–530-page
  report, so a model stage downstream has to chunk it.

[`tools/samples_report.py`](https://github.com/ufal/atrium-digital-convert/blob/research/tools/samples_report.py), on the `research` branch, measures all of this on a run. It prints a "Text defects" table, the quality model's
moves and what it judged (by kind of line), the pages whose only text is furniture, and the limits the run
suggests.
