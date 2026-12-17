"""The paper outline, rendered from one template two ways.

`templates/outline.md.j2` is the outline's prose in Markdown, with its tables, figures and
numbers written as template expressions. `render` returns it as HTML for the site, figures
inline, and as plain Markdown with each figure replaced by a one-line placeholder: the copy to
paste into the commenting document, so that copy is never typed by hand either.
"""

from __future__ import annotations

import jinja2
from markdown_it import MarkdownIt


def render(env: jinja2.Environment, ctx: dict) -> tuple[str, str]:
    tpl = env.get_template("outline.md.j2")
    build = {"commit": "", "ref": "main", "checks": ""}
    figure = lambda name, caption: (
        f'\n<figure class="fig">{ctx["fig"][name]}<figcaption>{caption}</figcaption></figure>\n'
    )
    smap = lambda slug, caption: (
        f'\n<div class="station" style="max-width:560px">{ctx["smaps"][slug]}<p><small>{caption}</small></p></div>\n'
    )
    md_site = tpl.render(**ctx, figure=figure, station_map=smap, build=build, root="../")
    placeholder = lambda name, caption: f"\n*[Figure: {caption} See the site.]*\n"
    md_plain = tpl.render(
        **ctx, figure=placeholder, station_map=placeholder, build=build, root="../"
    )
    html = MarkdownIt("commonmark", {"html": True}).enable("table").render(md_site)
    return html, md_plain
