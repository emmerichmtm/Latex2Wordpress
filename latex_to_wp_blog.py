#!/usr/bin/env python3
"""
latex_to_wp_blog.py

Convert a LaTeX source (article-like) into WordPress-compatible HTML for a blog post,
following these conventions:

- First line: <p> </p>
- Title: <p><b>...</b></p> from \\title{...} (or first \\section{...})
- Date: from \\date{...} or today's date (Europe/Helsinki)
- Author: fixed line: <p><em>Author: Michael Emmerich</em></p>
- LaTeX section headings become bold paragraphs: <p><b>Heading</b></p>
  (no <h1>-<h6> tags). The first "Introduction"/"Intro..." heading is omitted.
- Math:
  * inline: $...$ or \\( ... \\) -> $latex ... &fg=000000$
  * display: $$...$$, \\[...\\], or equation/align/gather/multline ->
      <p style="text-align:center;">$latex \\displaystyle ... &fg=000000$</p>
  * align-like envs kept as a single LaTeX block (wrapped in aligned/gathered).
  * \\label{...}, \\tag{...} removed from display math.
  * \\ref{...}, \\eqref{...} removed from running text (no expression references).
- Text formatting:
  \\textbf{...} -> <strong>...</strong>
  \\emph{...}   -> <em>...</em>
  \\url{URL} or \\href{URL}{TEXT} -> links
  itemize/enumerate -> <ul>/<ol>
  thebibliography -> <ul> ... </ul>
- HTML escaping:
  Escape &, <, > in normal text. Do not escape inside $latex ...$ wrappers.
- Avoid long dashes in headings and text: replace “—” and “–” with "-".

Usage:
  python latex_to_wp_blog.py input.tex -o output.html
  cat input.tex | python latex_to_wp_blog.py > output.html
"""

from __future__ import annotations

import argparse
import html
import re
import sys
from datetime import datetime
from typing import List, Optional, Tuple

try:
    from zoneinfo import ZoneInfo
    HELSINKI_TZ = ZoneInfo("Europe/Helsinki")
except Exception:
    HELSINKI_TZ = None

FG = "&fg=000000"


def today_yyyy_mm_dd() -> str:
    if HELSINKI_TZ is None:
        return datetime.now().date().isoformat()
    return datetime.now(HELSINKI_TZ).date().isoformat()


def strip_comments(tex: str) -> str:
    """Remove LaTeX comments. A '%' starts a comment unless escaped as '\\%'."""
    out_lines = []
    for line in tex.splitlines():
        i = 0
        while True:
            j = line.find('%', i)
            if j == -1:
                out_lines.append(line)
                break
            if j > 0 and line[j - 1] == '\\':
                i = j + 1
                continue
            out_lines.append(line[:j])
            break
    return "\n".join(out_lines)


def extract_document_body(tex: str) -> str:
    m1 = re.search(r'\\begin\{document\}', tex)
    m2 = re.search(r'\\end\{document\}', tex)
    if m1 and m2 and m2.start() > m1.end():
        return tex[m1.end():m2.start()]
    return tex


def find_matching_brace(s: str, open_idx: int) -> int:
    """Given s[open_idx]=='{', return matching '}' index (supports nesting)."""
    assert 0 <= open_idx < len(s) and s[open_idx] == '{'
    depth = 0
    i = open_idx
    while i < len(s):
        ch = s[i]
        if ch == '\\':
            i += 2
            continue
        if ch == '{':
            depth += 1
        elif ch == '}':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError("Unbalanced braces in LaTeX input.")


def parse_braced(s: str, brace_start: int) -> Tuple[str, int]:
    """Parse {...} starting at s[brace_start]=='{'. Returns (content, index_after)."""
    end = find_matching_brace(s, brace_start)
    return s[brace_start + 1:end], end + 1


def normalize_spaces(t: str) -> str:
    return re.sub(r'\s+', ' ', t.strip())


def crop_title(title: str, limit: int = 80) -> str:
    title = normalize_spaces(title)
    if len(title) <= limit:
        return title
    cut = title.rfind(' ', 0, max(1, limit - 1))
    if cut < 20:
        cut = limit - 1
    return title[:cut].rstrip() + "…"


def remove_long_dashes(text: str) -> str:
    return text.replace('—', '-').replace('–', '-')


def strip_math_from_text(text: str) -> str:
    """Remove math fragments from a LaTeX-ish string (best-effort)."""
    text = re.sub(r'\$\$(.*?)\$\$', '', text, flags=re.DOTALL)
    text = re.sub(r'\\\[(.*?)\\\]', '', text, flags=re.DOTALL)
    text = re.sub(r'\\\((.*?)\\\)', '', text, flags=re.DOTALL)
    text = re.sub(r'\$(.*?)\$', '', text, flags=re.DOTALL)
    return text


def _strip_wrapping_command(text: str, cmd: str) -> str:
    pat = f"\\\\{cmd}" + "{"
    i = 0
    out = []
    while i < len(text):
        j = text.find(pat, i)
        if j == -1:
            out.append(text[i:])
            break
        out.append(text[i:j])
        brace_start = j + len(pat) - 1
        try:
            inner, k = parse_braced(text, brace_start)
            out.append(inner)
            i = k
        except Exception:
            out.append(text[j:j + len(pat)])
            i = j + len(pat)
    return ''.join(out)


def strip_simple_wrappers(text: str) -> str:
    """Remove common formatting wrappers while keeping their content (best-effort)."""
    for cmd in ("textbf", "emph", "textrm", "textit", "texttt"):
        text = _strip_wrapping_command(text, cmd)
    return text


def latex_heading_to_plain(raw: str) -> str:
    """Heading/title to plain text: no math, no commands, no long dashes, cropped later."""
    t = raw.replace('\\\\', ' ')
    t = strip_math_from_text(t)
    t = strip_simple_wrappers(t)
    t = t.replace('{', '').replace('}', '')
    t = normalize_spaces(t)
    t = remove_long_dashes(t)
    return t


def wp_inline_math(math_src: str) -> str:
    return f"$latex {math_src} {FG}$"


def wp_display_math(math_src: str) -> str:
    return f'<p style="text-align:center;">$latex \\\\displaystyle {math_src} {FG}$</p>'


def remove_labels_and_tags(math_src: str) -> str:
    math_src = re.sub(r'\\label\{[^}]*\}', '', math_src)
    math_src = re.sub(r'\\tag\{[^}]*\}', '', math_src)
    return math_src.strip()


def env_math_to_src(env: str, inner: str) -> str:
    inner = remove_labels_and_tags(inner)
    base = env.replace('*', '')
    if base in ("align", "eqnarray"):
        return r'\begin{aligned}' + inner + r'\end{aligned}'
    if base == "gather":
        return r'\begin{gathered}' + inner + r'\end{gathered}'
    if base == "multline":
        return r'\begin{aligned}' + inner + r'\end{aligned}'
    return inner


def convert_inline(latex: str) -> str:
    """
    Convert running LaTeX text to HTML + WordPress math wrappers.
    Escapes &,<,> in normal text; does not escape inside math wrappers.
    Removes \\ref{...} and \\eqref{...} entirely.
    """
    s = latex
    out: List[str] = []
    i = 0

    def emit_text(ch: str) -> None:
        ch = remove_long_dashes(ch)
        out.append(html.escape(ch, quote=False))

    while i < len(s):
        # Remove expression references
        if s.startswith(r'\eqref{', i):
            try:
                _, k = parse_braced(s, i + len(r'\eqref'))
                i = k
            except Exception:
                i += len(r'\eqref')
            continue
        if s.startswith(r'\ref{', i):
            try:
                _, k = parse_braced(s, i + len(r'\ref'))
                i = k
            except Exception:
                i += len(r'\ref')
            continue

        # Inline math: \( ... \)
        if s.startswith(r'\(', i):
            j = s.find(r'\)', i + 2)
            if j != -1:
                out.append(wp_inline_math(s[i + 2:j]))
                i = j + 2
                continue

        # Inline math: $ ... $ (not $$)
        if s[i] == '$':
            if i + 1 < len(s) and s[i + 1] == '$':
                emit_text('$')
                i += 1
                continue
            j = i + 1
            while True:
                j = s.find('$', j)
                if j == -1:
                    break
                if s[j - 1] != '\\':
                    break
                j += 1
            if j != -1:
                out.append(wp_inline_math(s[i + 1:j]))
                i = j + 1
                continue

        # Explicit line breaks
        if s.startswith(r'\\', i):
            out.append('<br />')
            i += 2
            continue
        if s.startswith(r'\newline', i):
            out.append('<br />')
            i += len(r'\newline')
            continue

        # Formatting commands
        if s.startswith(r'\textbf{', i):
            inner, k = parse_braced(s, i + len(r'\textbf'))
            out.append('<strong>')
            out.append(convert_inline(inner))
            out.append('</strong>')
            i = k
            continue

        if s.startswith(r'\emph{', i):
            inner, k = parse_braced(s, i + len(r'\emph'))
            out.append('<em>')
            out.append(convert_inline(inner))
            out.append('</em>')
            i = k
            continue

        # Links
        if s.startswith(r'\href{', i):
            url, k1 = parse_braced(s, i + len(r'\href'))
            if k1 < len(s) and s[k1] == '{':
                txt, k2 = parse_braced(s, k1)
                url_norm = normalize_spaces(url)
                url_attr = html.escape(url_norm, quote=True)
                out.append(f'<a href="{url_attr}">')
                out.append(convert_inline(txt))
                out.append('</a>')
                i = k2
                continue

        if s.startswith(r'\url{', i):
            url, k = parse_braced(s, i + len(r'\url'))
            url_norm = normalize_spaces(url)
            url_attr = html.escape(url_norm, quote=True)
            url_txt = html.escape(url_norm, quote=False)
            out.append(f'<a href="{url_attr}">{url_txt}</a>')
            i = k
            continue

        # Escaped symbols
        if s.startswith(r'\%', i):
            emit_text('%')
            i += 2
            continue
        if s.startswith(r'\&', i):
            emit_text('&')
            i += 2
            continue
        if s.startswith(r'\_', i):
            emit_text('_')
            i += 2
            continue

        # Unknown command: emit literally
        if s[i] == '\\':
            m = re.match(r'\\[A-Za-z]+', s[i:])
            if m:
                for ch in m.group(0):
                    emit_text(ch)
                i += len(m.group(0))
                continue
            emit_text('\\')
            i += 1
            continue

        emit_text(s[i])
        i += 1

    return re.sub(r'\s{2,}', ' ', ''.join(out)).strip()


def split_paragraphs(text: str) -> List[str]:
    t = text.replace('\r\n', '\n').replace('\r', '\n')
    parts = re.split(r'\n\s*\n+', t)
    out = []
    for p in parts:
        p = p.strip()
        if not p:
            continue
        p = re.sub(r'\n+', ' ', p)
        out.append(p.strip())
    return out


def parse_list_items(inner: str) -> List[str]:
    t = inner.strip()
    parts = re.split(r'\\item(?:\[[^\]]*\])?\s*', t)
    return [p.strip() for p in parts if p.strip()]


def parse_bibliography_items(inner: str) -> List[str]:
    t = inner.strip()
    parts = re.split(r'\\bibitem\{[^}]*\}\s*', t)
    items = [p.strip() for p in parts if p.strip()]
    clean = []
    for it in items:
        it = it.replace(r'\newblock', ' ')
        it = re.sub(r'\s+', ' ', it).strip()
        clean.append(it)
    return clean


def extract_title_date(tex: str) -> Tuple[Optional[str], Optional[str]]:
    def grab(cmd: str) -> Optional[str]:
        idx = tex.find(f'\\{cmd}' + '{')
        if idx == -1:
            return None
        brace_start = idx + len(cmd) + 1
        try:
            inner, _ = parse_braced(tex, brace_start)
        except Exception:
            return None
        inner = inner.strip()
        return inner if inner else None

    return grab("title"), grab("date")


def next_token(body: str, pos: int) -> Optional[Tuple[str, int, str]]:
    candidates: List[Tuple[str, int, str]] = []

    m = re.search(r'\\(section|subsection|subsubsection|paragraph|subparagraph)\*?\{', body[pos:])
    if m:
        candidates.append(("heading", pos + m.start(), m.group(1)))

    m = re.search(r'\\begin\{(itemize|enumerate|thebibliography|equation\*?|align\*?|gather\*?|multline\*?|eqnarray\*?)\}', body[pos:])
    if m:
        candidates.append(("env", pos + m.start(), m.group(1)))

    dd = body.find('$$', pos)
    if dd != -1:
        candidates.append(("display_dollars", dd, "$$"))

    bb = body.find(r'\[', pos)
    if bb != -1:
        candidates.append(("display_brackets", bb, r'\['))

    if not candidates:
        return None
    return min(candidates, key=lambda x: x[1])


def convert_body_to_html(body: str) -> str:
    body = body.replace(r'\maketitle', '')

    blocks: List[str] = []
    pos = 0
    seen_first_section = False

    while True:
        tok = next_token(body, pos)
        if tok is None:
            for p in split_paragraphs(body[pos:]):
                c = convert_inline(p)
                if c:
                    blocks.append(f'<p>{c}</p>')
            break

        kind, start, meta = tok

        for p in split_paragraphs(body[pos:start]):
            c = convert_inline(p)
            if c:
                blocks.append(f'<p>{c}</p>')

        if kind == "heading":
            cmd = meta
            m = re.match(r'\\' + cmd + r'(\*)?\{', body[start:])
            if not m:
                pos = start + 1
                continue
            brace_start = start + m.end() - 1
            raw_title, k = parse_braced(body, brace_start)
            title_plain = crop_title(latex_heading_to_plain(raw_title), 80)

            if cmd == "section" and not seen_first_section:
                seen_first_section = True
                low = title_plain.lower().strip()
                if low == "introduction" or low.startswith("intro"):
                    pos = k
                    continue

            if title_plain:
                blocks.append(f'<p><b>{html.escape(title_plain, quote=False)}</b></p>')
            pos = k
            continue

        if kind == "env":
            env = meta
            begin_pat = r'\begin{' + env + '}'
            begin_end = start + len(begin_pat)
            end_pat = r'\end{' + env + '}'
            end_idx = body.find(end_pat, begin_end)
            if end_idx == -1:
                c = convert_inline(body[start:start + len(begin_pat)])
                if c:
                    blocks.append(f'<p>{c}</p>')
                pos = begin_end
                continue

            inner = body[begin_end:end_idx]
            pos = end_idx + len(end_pat)

            env_base = env.replace('*', '')

            if env_base in ("equation", "align", "gather", "multline", "eqnarray"):
                blocks.append(wp_display_math(env_math_to_src(env, inner)))
                continue

            if env_base in ("itemize", "enumerate"):
                items = parse_list_items(inner)
                tag = "ul" if env_base == "itemize" else "ol"
                li_html = []
                for it in items:
                    c = convert_inline(normalize_spaces(it))
                    if c:
                        li_html.append(f'<li>{c}</li>')
                blocks.append(f'<{tag}>\n  ' + "\n  ".join(li_html) + f'\n</{tag}>')
                continue

            if env_base == "thebibliography":
                items = parse_bibliography_items(inner)
                li_html = []
                for it in items:
                    c = convert_inline(it)
                    if c:
                        li_html.append(f'<li>{c}</li>')
                blocks.append('<ul>\n  ' + "\n  ".join(li_html) + '\n</ul>')
                continue

            for p in split_paragraphs(inner):
                c = convert_inline(p)
                if c:
                    blocks.append(f'<p>{c}</p>')
            continue

        if kind == "display_dollars":
            end = body.find('$$', start + 2)
            if end == -1:
                c = convert_inline("$$")
                if c:
                    blocks.append(f'<p>{c}</p>')
                pos = start + 2
                continue
            inner = body[start + 2:end]
            pos = end + 2
            blocks.append(wp_display_math(remove_labels_and_tags(inner)))
            continue

        if kind == "display_brackets":
            end = body.find(r'\]', start + 2)
            if end == -1:
                c = convert_inline(r'\[')
                if c:
                    blocks.append(f'<p>{c}</p>')
                pos = start + 2
                continue
            inner = body[start + 2:end]
            pos = end + 2
            blocks.append(wp_display_math(remove_labels_and_tags(inner)))
            continue

    blocks = [b for b in blocks if b.strip() not in ("<p></p>", "<p> </p>")]
    return "\n\n".join(blocks).strip() + "\n"


def latex_to_wordpress_html(tex: str) -> str:
    tex = strip_comments(tex)
    raw_title, raw_date = extract_title_date(tex)
    body = extract_document_body(tex)

    date_out = normalize_spaces(raw_date) if raw_date else today_yyyy_mm_dd()

    if raw_title:
        title_plain = latex_heading_to_plain(raw_title)
    else:
        m = re.search(r'\\section\*?\{', body)
        if m:
            try:
                inner, _ = parse_braced(body, m.end() - 1)
                title_plain = latex_heading_to_plain(inner)
            except Exception:
                title_plain = "Untitled"
        else:
            title_plain = "Untitled"
    title_plain = crop_title(title_plain, 80)

    meta_html = "\n".join([
        "<p> </p>",
        f"<p><b>{html.escape(title_plain, quote=False)}</b></p>",
        f"<p><em>Date: {html.escape(date_out, quote=False)}</em></p>",
        "<p><em>Author: Michael Emmerich</em></p>",
        "",
    ])

    return meta_html + convert_body_to_html(body)


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Convert LaTeX to WordPress-compatible blog HTML.")
    parser.add_argument("input", nargs="?", help="Input LaTeX file (.tex). If omitted, read from stdin.")
    parser.add_argument("-o", "--output", help="Output HTML file. If omitted, write to stdout.")
    args = parser.parse_args(argv)

    tex = open(args.input, "r", encoding="utf-8").read() if args.input else sys.stdin.read()
    out_html = latex_to_wordpress_html(tex)

    if args.output:
        with open(args.output, "w", encoding="utf-8") as f:
            f.write(out_html)
    else:
        sys.stdout.write(out_html)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
