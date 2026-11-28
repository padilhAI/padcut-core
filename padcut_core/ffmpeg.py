"""Build a single FFmpeg filter graph that applies the edit plan.

Each kept span becomes a ``trim``/``atrim`` pair; the pieces are concatenated and
the optional emphasis zoom runs on the joined video, so the whole edit renders in
one FFmpeg pass with no intermediate files. Every audio piece gets a 10 ms fade
in/out so jump cuts don't click.
"""

FADE = .01


def _t(x):
    return f'{x:.3f}'


def filter_graph(spans, video=True, audio=True, zoom_filters=()):
    """Return ``(graph, video_label, audio_label)`` for ``-filter_complex``."""
    if not spans:
        raise ValueError('Nothing to render: the plan has no spans.')
    if not (video or audio):
        raise ValueError('Need at least one stream.')
    parts, inputs = [], []
    for i, s in enumerate(spans):
        a, b = _t(s['start']), _t(s['end'])
        if video:
            parts.append(f'[0:v]trim=start={a}:end={b},setpts=PTS-STARTPTS[v{i}]')
            inputs.append(f'[v{i}]')
        if audio:
            dur = s['end'] - s['start']
            fades = f',afade=t=in:d={FADE},afade=t=out:st={_t(max(0, dur - FADE))}:d={FADE}' if dur > 4 * FADE else ''
            parts.append(f'[0:a]atrim=start={a}:end={b},asetpts=PTS-STARTPTS{fades}[a{i}]')
            inputs.append(f'[a{i}]')
    outs = ('[vc]' if video else '') + ('[ac]' if audio else '')
    parts.append(f"{''.join(inputs)}concat=n={len(spans)}:v={int(video)}:a={int(audio)}{outs}")
    v_label = '[vc]' if video else None
    if video and zoom_filters:
        parts.append('[vc]' + ','.join(zoom_filters) + '[vz]')
        v_label = '[vz]'
    return ';'.join(parts), v_label, ('[ac]' if audio else None)


def command(src, dst, spans, video=True, audio=True, zoom_filters=(), ffmpeg='ffmpeg'):
    """Full argv for rendering ``src`` into ``dst`` with the plan applied."""
    graph, v, a = filter_graph(spans, video, audio, zoom_filters)
    argv = [ffmpeg, '-v', 'error', '-y', '-i', str(src), '-filter_complex', graph]
    if v:
        argv += ['-map', v, '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '20']
    if a:
        argv += ['-map', a, '-c:a', 'aac', '-b:a', '160k']
    return argv + [str(dst)]
