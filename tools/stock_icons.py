# -*- coding: utf-8 -*-
"""网上下载的图标素材：集中存放 + 渲染成对比图。

素材来自 Iconify 开放图标库（https://iconify.design/），通过其公开 JSON API 取得
图标路径数据，再用本地 tools/svg_raster.py 栅格化。各图标集许可：

  * mdi (Material Design Icons)      Apache-2.0
  * tabler (Tabler Icons)            MIT
  * fluent (Fluent UI System Icons)  MIT
  * noto (Noto Emoji)                CC-BY 4.0 / OFL
  * twemoji (Twitter Emoji)          CC-BY 4.0

用法：
    python tools/stock_icons.py          # 生成原素材图与程序图标预览图
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from PIL import Image, ImageDraw, ImageFilter, ImageFont      # noqa: E402
import numpy as np                                            # noqa: E402
import svg_raster as R                                        # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_DIR = os.path.join(ROOT, 'assets', 'icon', 'stock')

# (显示名, 图标集, 图标名, viewBox 宽, viewBox 高, 类型, body)
ICONS = [
    ('警示三角 alert', 'mdi', 'alert', 24, 24, 'mono',
     '<path fill="currentColor" d="M13 14h-2V9h2m0 9h-2v-2h2M1 21h22L12 2z"/>'),
    ('八边警示 alert-octagon', 'mdi', 'alert-octagon', 24, 24, 'mono',
     '<path fill="currentColor" d="M13 13h-2V7h2m-2 8h2v2h-2m4.73-14H8.27L3 8.27v7.46L8.27 21h7.46L21 15.73V8.27z"/>'),
    ('爆炸警示 alert-decagram', 'mdi', 'alert-decagram', 24, 24, 'mono',
     '<path fill="currentColor" d="m23 12l-2.44-2.78l.34-3.68l-3.61-.82l-1.89-3.18L12 3L8.6 1.54L6.71 4.72l-3.61.81l.34 3.68L1 12l2.44 2.78l-.34 3.69l3.61.82l1.89 3.18L12 21l3.4 1.46l1.89-3.18l3.61-.82l-.34-3.68zm-10 5h-2v-2h2zm0-4h-2V7h2z"/>'),
    ('盾牌警示 shield-alert', 'mdi', 'shield-alert', 24, 24, 'mono',
     '<path fill="currentColor" d="M12 1L3 5v6c0 5.55 3.84 10.74 9 12c5.16-1.26 9-6.45 9-12V5M11 7h2v6h-2m0 2h2v2h-2"/>'),
    ('盾牌警示(线) shield-alert-outline', 'mdi', 'shield-alert-outline', 24, 24, 'mono',
     '<path fill="currentColor" d="M21 11c0 5.55-3.84 10.74-9 12c-5.16-1.26-9-6.45-9-12V5l9-4l9 4zm-9 10c3.75-1 7-5.46 7-9.78V6.3l-7-3.12L5 6.3v4.92C5 15.54 8.25 20 12 21M11 7h2v6h-2zm0 8h2v2h-2z"/>'),
    ('警报铃 bell-alert', 'mdi', 'bell-alert', 24, 24, 'mono',
     '<path fill="currentColor" d="M23 7v6h-2V7m0 8h2v2h-2M12 2a2 2 0 0 0-2 2a2 2 0 0 0 0 .29C7.12 5.14 5 7.82 5 11v6l-2 2v1h18v-1l-2-2v-6c0-3.18-2.12-5.86-5-6.71A2 2 0 0 0 14 4a2 2 0 0 0-2-2m-2 19a2 2 0 0 0 2 2a2 2 0 0 0 2-2Z"/>'),
    ('文件警示 file-alert', 'mdi', 'file-alert', 24, 24, 'mono',
     '<path fill="currentColor" d="M20 17h2v-2h-2zm0-10v6h2V7M4 2c-1.11 0-2 .89-2 2v16c0 1.11.89 2 2 2h12c1.11 0 2-.89 2-2V8l-6-6m-1 1.5L16.5 9H11Z"/>'),
    ('数据库警示 database-alert', 'mdi', 'database-alert', 24, 24, 'mono',
     '<path fill="currentColor" d="M18 7c0 2.21-3.58 4-8 4S2 9.21 2 7s3.58-4 8-4s8 1.79 8 4m-8 11c-4.42 0-8-1.79-8-4v3c0 2.21 3.58 4 8 4s8-1.79 8-4v-3c0 2.21-3.58 4-8 4m0-5c-4.42 0-8-1.79-8-4v3c0 2.21 3.58 4 8 4s8-1.79 8-4V9c0 2.21-3.58 4-8 4m10 4h2v-2h-2zm0-10v6h2V7z"/>'),
    ('清单警示 clipboard-alert', 'mdi', 'clipboard-alert', 24, 24, 'mono',
     '<path fill="currentColor" d="M12 5a1 1 0 0 1-1-1a1 1 0 0 1 1-1a1 1 0 0 1 1 1a1 1 0 0 1-1 1m1 9h-2V8h2m0 10h-2v-2h2m6-13h-4.18C14.4 1.84 13.3 1 12 1s-2.4.84-2.82 2H5a2 2 0 0 0-2 2v14a2 2 0 0 0 2 2h14a2 2 0 0 0 2-2V5a2 2 0 0 0-2-2"/>'),
    ('三角警示(线) tabler', 'tabler', 'alert-triangle', 24, 24, 'mono',
     '<path fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v4m-1.637-9.409L2.257 17.125a1.914 1.914 0 0 0 1.636 2.871h16.214a1.914 1.914 0 0 0 1.636-2.87L13.637 3.59a1.914 1.914 0 0 0-3.274 0M12 16h.01"/>'),
    ('盾牌感叹(线) tabler', 'tabler', 'shield-exclamation', 24, 24, 'mono',
     '<path fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15.04 19.745c-.942.551-1.964.976-3.04 1.255A12 12 0 0 1 3.5 6A12 12 0 0 0 12 3a12 12 0 0 0 8.5 3a12 12 0 0 1 .195 6.015M19 16v3m0 3v.01"/>'),
    ('响铃(线) tabler', 'tabler', 'bell-ringing', 24, 24, 'mono',
     '<path fill="none" stroke="currentColor" stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M10 5a2 2 0 0 1 4 0a7 7 0 0 1 4 6v3a4 4 0 0 0 2 3H4a4 4 0 0 0 2-3v-3a7 7 0 0 1 4-6M9 17v1a3 3 0 0 0 6 0v-1m6-10.273A11.05 11.05 0 0 0 18.206 3M3 6.727A11.05 11.05 0 0 1 5.792 3"/>'),
    ('警示三角(实) fluent', 'fluent', 'warning-24-filled', 24, 24, 'mono',
     '<path fill="currentColor" d="M9.138 3.707c1.228-2.276 4.493-2.276 5.721 0l6.743 12.502c1.168 2.165-.4 4.793-2.86 4.793H5.255c-2.46 0-4.028-2.628-2.86-4.793zM12.001 15a1 1 0 1 0 0 2a1 1 0 0 0 0-2m0-7.5a.75.75 0 0 0-.75.75v4.5a.75.75 0 0 0 1.5 0v-4.5A.75.75 0 0 0 12 7.5"/>'),
    ('盾牌错误(实) fluent', 'fluent', 'shield-error-24-filled', 24, 24, 'mono',
     '<path fill="currentColor" d="M20.25 5c-2.663 0-5.258-.943-7.8-2.85a.75.75 0 0 0-.9 0C9.008 4.057 6.413 5 3.75 5a.75.75 0 0 0-.75.75V11c0 5.001 2.958 8.676 8.725 10.948a.75.75 0 0 0 .55 0C18.042 19.676 21 16 21 11V5.75a.75.75 0 0 0-.75-.75m-8.993 2.63a.75.75 0 0 1 1.486 0l.007.102v6.5l-.007.102a.75.75 0 0 1-1.486 0l-.007-.102v-6.5zM12 18a1 1 0 1 1 0-2a1 1 0 0 1 0 2"/>'),
    ('警报铃(实) fluent', 'fluent', 'alert-24-filled', 24, 24, 'mono',
     '<path fill="currentColor" d="M9.042 19.003h5.916a3 3 0 0 1-5.916 0m2.958-17a7.5 7.5 0 0 1 7.5 7.5v4l1.418 3.16A.95.95 0 0 1 20.052 18h-16.1a.95.95 0 0 1-.867-1.338l1.415-3.16V9.49l.005-.25A7.5 7.5 0 0 1 12 2.004"/>'),
    ('警示三角(彩) twemoji', 'twemoji', 'warning', 36, 36, 'color',
     '<path fill="#ffcc4d" d="M2.653 35C.811 35-.001 33.662.847 32.027L16.456 1.972c.849-1.635 2.238-1.635 3.087 0l15.609 30.056c.85 1.634.037 2.972-1.805 2.972z"/>'
     '<path fill="#231f20" d="M15.583 28.953a2.42 2.42 0 0 1 2.419-2.418a2.42 2.42 0 0 1 2.418 2.418a2.42 2.42 0 0 1-2.418 2.419a2.42 2.42 0 0 1-2.419-2.419m.186-18.293c0-1.302.961-2.108 2.232-2.108c1.241 0 2.233.837 2.233 2.108v11.938c0 1.271-.992 2.108-2.233 2.108c-1.271 0-2.232-.807-2.232-2.108z"/>'),
    ('盾牌(彩) twemoji', 'twemoji', 'shield', 36, 36, 'color',
     '<path fill="#ccd6dd" d="M33 3c-7-3-15-3-15-3S10 0 3 3C0 18 3 31 18 36c15-5 18-18 15-33"/>'
     '<path fill="#55acee" d="M18 33.884C6.412 29.729 1.961 19.831 4.76 4.444C11.063 2.029 17.928 2 18 2c.071 0 6.958.04 13.24 2.444c2.799 15.387-1.652 25.285-13.24 29.44"/>'
     '<path fill="#269" d="M31.24 4.444C24.958 2.04 18.071 2 18 2v31.884c11.588-4.155 16.039-14.053 13.24-29.44"/>'),
]

PALETTES = {
    'blue': (('#3E97F5', '#123A86'), (255, 255, 255)),
    'dark': (('#28425F', '#0D1727'), (255, 196, 77)),
    'red': (('#EC5638', '#9C1206'), (255, 255, 255)),
}


def gradient(size, c1, c2):
    s = size
    ys, xs = np.mgrid[0:s, 0:s]
    t = ((xs + ys) / (2.0 * (s - 1)))[..., None]
    a = np.array([int(c1[i:i + 2], 16) for i in (1, 3, 5)], dtype=float)
    b = np.array([int(c2[i:i + 2], 16) for i in (1, 3, 5)], dtype=float)
    arr = a[None, None, :] * (1 - t) + b[None, None, :] * t
    return Image.fromarray(arr.astype('uint8'), 'RGB').convert('RGBA')


def rounded(size, radius_ratio=0.20):
    mask = Image.new('L', (size, size), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, size - 1, size - 1], radius=int(size * radius_ratio), fill=255)
    return mask


def render(entry, size, color=(255, 255, 255)):
    _, _, _, w, h, kind, body = entry
    hue = (0, 0, 0) if kind == 'color' else color
    return R.render_svg_body(body, size, current_color=hue, vb_w=w, vb_h=h)


def app_preview(entry, size, style):
    kind = entry[5]
    if kind == 'color':
        icon = render(entry, int(size * 0.92))
        canvas = Image.new('RGBA', (size, size), (0, 0, 0, 0))
        shadow = Image.new('L', (size, size), 0)
        shadow.paste(icon.split()[3], (int(size * 0.04), int(size * 0.06)))
        shadow = shadow.filter(ImageFilter.GaussianBlur(size * 0.03))
        dark = Image.new('RGBA', (size, size), (12, 22, 40, 150))
        canvas = Image.alpha_composite(canvas, Image.composite(
            dark, Image.new('RGBA', (size, size), (0, 0, 0, 0)), shadow))
        canvas.alpha_composite(icon, (int(size * 0.04), int(size * 0.04)))
        return canvas
    (c1, c2), fg = PALETTES[style]
    tile = gradient(size, c1, c2)
    tile.putalpha(rounded(size))
    icon = render(entry, int(size * 0.62), fg)
    off = (size - icon.size[0]) // 2
    tile.alpha_composite(icon, (off, off))
    return tile


def _font(px):
    try:
        return ImageFont.truetype('C:/Windows/Fonts/msyh.ttc', px)
    except OSError:
        return ImageFont.load_default()


def build_raw_sheet(path):
    """原素材一览：中性灰底上的实际图形。"""
    cols = 6
    cell_w, cell_h = 240, 210
    rows = (len(ICONS) + cols - 1) // cols
    sheet = Image.new('RGB', (cell_w * cols, cell_h * rows), (150, 156, 164))
    d = ImageDraw.Draw(sheet)
    f = _font(19)
    for i, entry in enumerate(ICONS):
        cx, cy = (i % cols) * cell_w, (i // cols) * cell_h
        d.rectangle([cx + 6, cy + 6, cx + cell_w - 7, cy + cell_h - 7],
                    fill=(178, 184, 192))
        img = render(entry, 140, (255, 255, 255))
        sheet.paste(img, (cx + (cell_w - 140) // 2, cy + 14), img)
        label = entry[0]
        d.text((cx + 12, cy + cell_h - 46), label, fill=(28, 32, 38), font=f)
    sheet.save(path)
    return path


def build_app_sheet(path, style='blue'):
    """套用为程序图标后的效果：圆角底板 + 大中小尺寸。"""
    cols = 5
    cell_w, cell_h = 280, 340
    rows = (len(ICONS) + cols - 1) // cols
    sheet = Image.new('RGB', (cell_w * cols, cell_h * rows), (150, 156, 164))
    d = ImageDraw.Draw(sheet)
    f = _font(19)
    for i, entry in enumerate(ICONS):
        cx, cy = (i % cols) * cell_w, (i // cols) * cell_h
        big = app_preview(entry, 190, style)
        sheet.paste(big, (cx + (cell_w - 190) // 2, cy + 42), big)
        x = cx + 24
        for sz in (64, 48, 32, 16):
            small = app_preview(entry, sz, style)
            sheet.paste(small, (x, cy + 244), small)
            x += 66
        d.text((cx + 12, cy + 12), entry[0], fill=(24, 28, 34), font=f)
    sheet.save(path)
    return path


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    print('原素材图：', build_raw_sheet(os.path.join(OUT_DIR, 'raw.png')))
    for style in ('blue', 'dark'):
        print(f'程序图标预览（{style}）：',
              build_app_sheet(os.path.join(OUT_DIR, f'app_{style}.png'), style))


if __name__ == '__main__':
    main()
