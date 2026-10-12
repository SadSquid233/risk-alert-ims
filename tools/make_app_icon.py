# -*- coding: utf-8 -*-
"""由原始设计图生成程序图标 assets/icon/app.ico。

源图 assets/icon/source/icon_source.png 是 2048x2048 的白底设计稿：
一块带圆角的青蓝贴片，右下方白边处有生成工具的水印。

处理步骤：
  1. 按"青蓝贴片"颜色定位贴片外接矩形（水印是浅灰、贴片外的柔和投影也偏浅，
     都低于该颜色的判定阈值，因此不会把水印或投影算进来）；
  2. 取外接矩形中心的最小正方形并内缩 inset，保证裁切边完全落在贴片内部，
     不会残留白边；
  3. 以贴片圆角半径减去 inset 生成圆角遮罩（4 倍超采样后降采样，边缘平滑），
     作为 alpha 通道，圆角外变透明；
  4. 输出多尺寸 app.ico 与 256px 预览 app.png。

用法：
    python tools/make_app_icon.py
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, 'assets', 'icon', 'source', 'icon_source.png')
OUT_DIR = os.path.join(ROOT, 'assets', 'icon')
ICO_SIZES = [256, 128, 64, 48, 32, 24, 16]
INSET = 2                      # 裁切边相对贴片边缘内缩的像素数（防白边）
SUPERSAMPLE = 4                # 圆角遮罩超采样倍数


def detect_tile(rgb):
    """定位贴片：返回 (x0, y0, x1, y1, 圆角半径)。"""
    a = rgb.astype(np.int16)
    h, w = a.shape[:2]
    teal = ((a[:, :, 2] > 120) & (a[:, :, 1] > 110)
            & (a[:, :, 0] < 160) & (a[:, :, 0] > 20))
    cols = np.flatnonzero(teal.sum(axis=0) > h * 0.2)
    rows = np.flatnonzero(teal.sum(axis=1) > w * 0.2)
    if not len(cols) or not len(rows):
        raise SystemExit('未能定位贴片，请检查源图')
    x0, x1, y0, y1 = int(cols.min()), int(cols.max()), int(rows.min()), int(rows.max())

    # 圆角半径：贴片最上面一行里，首个"内容像素"距离左边界的横向偏移量
    dist = (255 - a.min(axis=2)) > 25
    first = np.flatnonzero(dist[y0, x0:x1 + 1])
    radius = int(first.min()) if len(first) else 0
    return x0, y0, x1, y1, radius


def rounded_alpha(side, radius):
    big = side * SUPERSAMPLE
    mask = Image.new('L', (big, big), 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        [0, 0, big - 1, big - 1], radius=radius * SUPERSAMPLE, fill=255)
    return mask.resize((side, side), Image.LANCZOS)


def main():
    if not os.path.exists(SRC):
        raise SystemExit('缺少源图：' + SRC)
    src = Image.open(SRC).convert('RGB')
    x0, y0, x1, y1, radius = detect_tile(np.asarray(src))
    print(f'贴片外接矩形 x {x0}-{x1}  y {y0}-{y1}  圆角半径 {radius}')

    cx, cy = (x0 + x1) / 2.0, (y0 + y1) / 2.0
    side = min(x1 - x0 + 1, y1 - y0 + 1)
    half = side / 2.0 - INSET
    box = (int(round(cx - half)), int(round(cy - half)),
           int(round(cx + half)), int(round(cy + half)))
    tile = src.crop(box)
    side = tile.size[0]
    print(f'裁切 {box} -> {tile.size}，遮罩圆角半径 {max(1, radius - INSET)}')

    master = tile.convert('RGBA')
    master.putalpha(rounded_alpha(side, max(1, radius - INSET)))

    os.makedirs(OUT_DIR, exist_ok=True)
    ico = os.path.join(OUT_DIR, 'app.ico')
    master.save(ico, format='ICO', sizes=[(s, s) for s in ICO_SIZES])
    master.resize((256, 256), Image.LANCZOS).save(os.path.join(OUT_DIR, 'app.png'))
    print('图标：', ico, f'({os.path.getsize(ico)} bytes)')
    print('预览：', os.path.join(OUT_DIR, 'app.png'))


if __name__ == '__main__':
    main()
