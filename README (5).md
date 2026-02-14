# LaTeX → WordPress HTML Converter (Blog Style)

This project contains a small Python script that converts a LaTeX blog-post source into **WordPress-compatible HTML**.

It implements the formatting rules we refined:
- A blank first line (`<p> </p>`) for indentation/spacing.
- Title as **bold paragraph** (not a heading tag).
- Date from `\date{...}` or today (Europe/Helsinki), and a fixed author line.
- **No HTML heading tags** (`<h1>...<h6>`): LaTeX section headings become **bold paragraphs**.
- WordPress LaTeX wrappers for math (`$latex ... &fg=000000$`).
- **No expression references**: `\ref{...}` / `\eqref{...}` are removed (and `\label{...}` is removed from math blocks).
- Lists, links, and common inline formatting are converted.
- Escapes `&`, `<`, `>` in normal text, but never inside math wrappers.
- Replaces long dashes (`—`, `–`) with a normal hyphen (`-`) in headings and text.

## Files

- `latex_to_wp_blog.py` — converter script
- `README.md` — this file

## Requirements

- Python **3.9+** recommended (timezone handling via `zoneinfo`).
- No external libraries required.

## Usage

### Convert a `.tex` file to HTML

```bash
python latex_to_wp_blog.py input.tex -o output.html
```

### Or use stdin/stdout

```bash
cat input.tex | python latex_to_wp_blog.py > output.html
```

## Output structure

The output starts with:

```html
<p> </p>
<p><b>TITLE</b></p>
<p><em>Date: YYYY-MM-DD</em></p>
<p><em>Author: Michael Emmerich</em></p>
```

Then the converted content.

## Supported LaTeX constructs (best-effort)

### Headings → bold paragraphs
- `\section{...}`, `\subsection{...}`, `\subsubsection{...}`, `\paragraph{...}`, `\subparagraph{...}`
- The first section titled **Introduction** (or starting with **Intro**) is omitted.
- Heading text is cropped to ~80 characters, with `…` if needed.
- Any math inside headings is removed.

### Inline formatting
- `\textbf{...}` → `<strong>...</strong>`
- `\emph{...}` → `<em>...</em>`

### Links
- `\url{URL}` → `<a href="URL">URL</a>`
- `\href{URL}{TEXT}` → `<a href="URL">TEXT</a>`

### Lists
- `itemize` → `<ul><li>...</li></ul>`
- `enumerate` → `<ol><li>...</li></ol>`

### Bibliography
- `thebibliography` → `<ul><li>...</li></ul>` (drops `\bibitem{key}` keys)

### Math
- Inline: `$...$` and `\( ... \)` → `$latex ... &fg=000000$`
- Display: `$$...$$`, `\[...\]`, and these environments:
  `equation`, `align`, `gather`, `multline`, `eqnarray`
  →
  `<p style="text-align:center;">$latex \displaystyle ... &fg=000000$</p>`

For multiline environments (e.g., `align`), the content is kept as a **single** LaTeX block,
wrapped in `\begin{aligned}...\end{aligned}` (or `gathered` as appropriate).

## Known limitations

This is a pragmatic converter, not a full LaTeX engine.
- Custom macros and unusual environments may need manual tweaks.
- Very complex list items (multiple paragraphs) are flattened into a single `<li>`.
- Some accent macros may remain as LaTeX commands; using UTF-8 input is recommended.

## Customizing

To add support for more environments:
- Extend the environment regex in `next_token()`.
- Add handling in `convert_body_to_html()`.

To add more inline commands:
- Extend `convert_inline()`.
