"""Render an edit plan as a standalone SVG timeline (source vs. output)."""
from html import escape

COLORS = {
    'bg': '#14110F', 'text': '#F4EFEA', 'muted': '#9D9D9F', 'grid': '#2E2925',
    'keep': '#FF7900', 'pause': '#3A3430', 'retake': '#E5484D', 'repeat': '#E5484D',
    'stutter': '#F5A524', 'zoom': '#7CC4FA',
}
KIND_LABEL = {'retake': 'retake', 'repeat': 'repeat', 'stutter': 'stutter'}


def render(words, spans, removed, duration, zoom_windows=(), width=1200, title='Edit plan'):
    pad, label_w = 24, 96
    track_w = width - 2 * pad - label_w
    x0 = pad + label_w
    out_len = sum(s['end'] - s['start'] for s in spans)

    def sx(t):
        return x0 + t / duration * track_w

    rows = []
    y = 64
    rows.append(f'<text x="{pad}" y="34" class="h">{escape(title)}</text>')
    rows.append(f'<text x="{width - pad}" y="34" class="m" text-anchor="end">'
                f'{duration:.1f} s → {out_len:.1f} s ({(1 - out_len / duration) * 100:.0f}% shorter)</text>')

    # time grid
    step = 1 if duration <= 20 else 5
    t = 0
    while t <= duration + 1e-6:
        x = sx(t)
        rows.append(f'<line x1="{x:.1f}" y1="{y - 6}" x2="{x:.1f}" y2="{y + 150}" class="g"/>')
        rows.append(f'<text x="{x:.1f}" y="{y - 10}" class="s" text-anchor="middle">{t:g}s</text>')
        t += step

    # source row: everything is a cut pause unless kept or removed for a reason
    rows.append(f'<text x="{pad}" y="{y + 22}" class="l">Source</text>')
    rows.append(f'<rect x="{x0}" y="{y + 6}" width="{track_w}" height="26" rx="3" fill="{COLORS["pause"]}"/>')
    for s in spans:
        rows.append(f'<rect x="{sx(s["start"]):.1f}" y="{y + 6}" width="{max(1, sx(s["end"]) - sx(s["start"])):.1f}" '
                    f'height="26" fill="{COLORS["keep"]}"/>')
    for r in removed:
        rows.append(f'<rect x="{sx(r["start"]):.1f}" y="{y + 6}" width="{max(2, sx(r["end"]) - sx(r["start"])):.1f}" '
                    f'height="26" fill="{COLORS[r["kind"]]}"/>')

    # one tick per ASR word under the source row: cuts only ever land between them
    wy = y + 40
    rows.append(f'<text x="{pad}" y="{wy + 10}" class="s">words</text>')
    for w in words:
        width = max(1.5, sx(w['end']) - sx(w['start']) - 1.5)
        rows.append(f'<rect x="{sx(w["start"]):.1f}" y="{wy}" width="{width:.1f}" '
                    f'height="12" rx="2" fill="{COLORS["muted"]}"><title>{escape(w["word"])} '
                    f'{w["start"]:.2f}–{w["end"]:.2f}s</title></rect>')

    # output row
    oy = y + 70
    rows.append(f'<text x="{pad}" y="{oy + 22}" class="l">Output</text>')
    cursor = 0.0
    for s in spans:
        d = s['end'] - s['start']
        rows.append(f'<rect x="{sx(cursor):.1f}" y="{oy + 6}" width="{max(1, sx(cursor + d) - sx(cursor) - 1):.1f}" '
                    f'height="26" fill="{COLORS["keep"]}"/>')
        cursor += d
    for a, b in zoom_windows:
        rows.append(f'<rect x="{sx(a):.1f}" y="{oy + 36}" width="{sx(b) - sx(a):.1f}" height="6" rx="3" '
                    f'fill="{COLORS["zoom"]}"/>')

    # legend + list of removals
    ly = oy + 74
    legend = [('keep', 'kept speech'), ('pause', 'cut pause'), ('retake', 'retake / repeat'),
              ('stutter', 'drawn-out sound'), ('zoom', 'emphasis zoom')]
    lx = x0
    for key, text in legend:
        rows.append(f'<rect x="{lx}" y="{ly - 10}" width="12" height="12" rx="2" fill="{COLORS[key]}"/>')
        rows.append(f'<text x="{lx + 18}" y="{ly}" class="m">{text}</text>')
        lx += 30 + 7.2 * len(text)
    for n, r in enumerate(removed):
        rows.append(f'<text x="{x0}" y="{ly + 26 + n * 18}" class="m">'
                    f'<tspan fill="{COLORS[r["kind"]]}">{KIND_LABEL[r["kind"]]}</tspan>  '
                    f'{r["start"]:.2f}–{r["end"]:.2f}s  “{escape(r["text"])}”</text>')
    height = ly + 26 + len(removed) * 18 + 8

    style = (f'.h{{font:600 18px system-ui,sans-serif;fill:{COLORS["text"]}}}'
             f'.l{{font:600 13px system-ui,sans-serif;fill:{COLORS["text"]}}}'
             f'.m{{font:13px system-ui,sans-serif;fill:{COLORS["muted"]}}}'
             f'.s{{font:11px system-ui,sans-serif;fill:{COLORS["muted"]}}}'
             f'.w{{font:11px system-ui,sans-serif;fill:{COLORS["text"]}}}'
             f'.g{{stroke:{COLORS["grid"]};stroke-width:1}}')
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height:.0f}" '
            f'viewBox="0 0 {width} {height:.0f}" role="img" aria-label="{escape(title)}">'
            f'<style>{style}</style><rect width="100%" height="100%" rx="10" fill="{COLORS["bg"]}"/>'
            + ''.join(rows) + '</svg>')
