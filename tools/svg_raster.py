# -*- coding: utf-8 -*-
"""极简 SVG 栅格化器（图标子集）。

本机没有 cairosvg / rsvg-convert / ImageMagick，沙箱又禁止浏览器无头渲染
（crashpad 无法 OpenProcess），因此自带一个够用的实现：

  * 图元：path / rect / circle / ellipse / polygon / polyline / line
  * path 命令：M L H V C S Q T A Z（含相对形式与隐式重复）
  * 填充：nonzero 与 evenodd 两种填充规则（自带扫描线，非 Pillow 多边形）
  * 描边：圆头圆角连接（栈式 Pillow 线段 + 端点圆）
  * 变换：translate / scale / rotate / matrix，<g> 属性继承
  * 3 倍超采样后盒式降采样得到抗锯齿结果

仅面向单色或少量路径的图标 SVG，不作为通用 SVG 渲染器。
"""
import math
import re

import numpy as np
from PIL import Image, ImageDraw

# --------------------------------------------------------------------------
# path 解析
# --------------------------------------------------------------------------

_TOKEN_RE = re.compile(
    r'([MmLlHhVvCcSsQqTtAaZz])|([-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?)')

_ARGC = {'M': 2, 'L': 2, 'H': 1, 'V': 1, 'C': 6, 'S': 4, 'Q': 4, 'T': 2, 'A': 7, 'Z': 0}


def _tokenize(d):
    out = []
    for m in _TOKEN_RE.finditer(d):
        if m.group(1):
            out.append(m.group(1))
        elif m.group(2):
            out.append(float(m.group(2)))
    return out


def _bezier3(p0, p1, p2, p3):
    span = (math.dist(p0, p1) + math.dist(p1, p2) + math.dist(p2, p3))
    n = int(max(6, min(80, span / 1.2 + 6)))
    out = []
    for i in range(1, n + 1):
        t = i / n
        m = 1.0 - t
        out.append((m ** 3 * p0[0] + 3 * m * m * t * p1[0] + 3 * m * t * t * p2[0] + t ** 3 * p3[0],
                    m ** 3 * p0[1] + 3 * m * m * t * p1[1] + 3 * m * t * t * p2[1] + t ** 3 * p3[1]))
    return out


def _bezier2(p0, p1, p2):
    span = math.dist(p0, p1) + math.dist(p1, p2)
    n = int(max(6, min(80, span / 1.2 + 6)))
    out = []
    for i in range(1, n + 1):
        t = i / n
        m = 1.0 - t
        out.append((m * m * p0[0] + 2 * m * t * p1[0] + t * t * p2[0],
                    m * m * p0[1] + 2 * m * t * p1[1] + t * t * p2[1]))
    return out


def _arc_points(x1, y1, rx, ry, phi_deg, large_arc, sweep, x2, y2):
    """椭圆弧端点参数化 -> 折线（SVG 规范 F.6.5）。"""
    if rx == 0 or ry == 0 or (x1 == x2 and y1 == y2):
        return [(x2, y2)]
    phi = math.radians(phi_deg)
    cp, sp = math.cos(phi), math.sin(phi)
    dx2, dy2 = (x1 - x2) / 2.0, (y1 - y2) / 2.0
    x1p = cp * dx2 + sp * dy2
    y1p = -sp * dx2 + cp * dy2
    rx, ry = abs(rx), abs(ry)
    lam = (x1p / rx) ** 2 + (y1p / ry) ** 2
    if lam > 1:
        s = math.sqrt(lam)
        rx *= s
        ry *= s
    num = rx * rx * ry * ry - rx * rx * y1p * y1p - ry * ry * x1p * x1p
    den = rx * rx * y1p * y1p + ry * ry * x1p * x1p
    co = math.sqrt(max(0.0, num / den)) if den else 0.0
    if bool(large_arc) == bool(sweep):
        co = -co
    cxp = co * rx * y1p / ry
    cyp = -co * ry * x1p / rx
    cx = cp * cxp - sp * cyp + (x1 + x2) / 2.0
    cy = sp * cxp + cp * cyp + (y1 + y2) / 2.0

    def angle(ux, uy, vx, vy):
        n = math.hypot(ux, uy) * math.hypot(vx, vy)
        a = math.acos(max(-1.0, min(1.0, (ux * vx + uy * vy) / n))) if n else 0.0
        return -a if ux * vy - uy * vx < 0 else a

    ux, uy = (x1p - cxp) / rx, (y1p - cyp) / ry
    vx, vy = (-x1p - cxp) / rx, (-y1p - cyp) / ry
    theta1 = angle(1.0, 0.0, ux, uy)
    dtheta = angle(ux, uy, vx, vy)
    if not sweep and dtheta > 0:
        dtheta -= 2 * math.pi
    elif sweep and dtheta < 0:
        dtheta += 2 * math.pi
    n = int(max(4, min(180, abs(dtheta) / (math.pi / 36) + 2)))
    out = []
    for i in range(1, n + 1):
        t = theta1 + dtheta * i / n
        out.append((cx + rx * math.cos(t) * cp - ry * math.sin(t) * sp,
                    cy + rx * math.cos(t) * sp + ry * math.sin(t) * cp))
    return out


def parse_path(d):
    """返回轮廓列表；每个轮廓是 [(x, y), ...]。"""
    toks = _tokenize(d)
    i = 0
    contours, cur = [], []
    x = y = sx = sy = 0.0
    cmd = None
    prev_c2 = prev_q = None
    n = len(toks)

    def take(k):
        nonlocal i
        vals = [float(v) for v in toks[i:i + k]]
        i += k
        return vals

    while i < n:
        if isinstance(toks[i], str):
            cmd = toks[i]
            i += 1
            if cmd in 'Zz':
                if cur:
                    cur.append((sx, sy))
                    contours.append(cur)
                    cur = []
                x, y = sx, sy
                prev_c2 = prev_q = None
                continue
        elif cmd is None:
            raise ValueError('路径未以命令开头')
        c = cmd
        rel = c.islower()
        C = c.upper()
        if C == 'M':
            a, b = take(2)
            x, y = (x + a, y + b) if rel else (a, b)
            sx, sy = x, y
            if cur:
                contours.append(cur)
            cur = [(x, y)]
            cmd = 'l' if rel else 'L'
            prev_c2 = prev_q = None
            continue
        if C == 'L':
            a, b = take(2)
            x, y = (x + a, y + b) if rel else (a, b)
            cur.append((x, y))
        elif C == 'H':
            (a,) = take(1)
            x = x + a if rel else a
            cur.append((x, y))
        elif C == 'V':
            (a,) = take(1)
            y = y + a if rel else a
            cur.append((x, y))
        elif C == 'C':
            a, b, cc, dd, e, f = take(6)
            if rel:
                a, b, cc, dd, e, f = x + a, y + b, x + cc, y + dd, x + e, y + f
            cur += _bezier3((x, y), (a, b), (cc, dd), (e, f))
            prev_c2, x, y = (cc, dd), e, f
        elif C == 'S':
            a, b, e, f = take(4)
            if rel:
                a, b, e, f = x + a, y + b, x + e, y + f
            c1 = (x, y) if prev_c2 is None else (2 * x - prev_c2[0], 2 * y - prev_c2[1])
            cur += _bezier3((x, y), c1, (a, b), (e, f))
            prev_c2, x, y = (a, b), e, f
        elif C == 'Q':
            a, b, e, f = take(4)
            if rel:
                a, b, e, f = x + a, y + b, x + e, y + f
            cur += _bezier2((x, y), (a, b), (e, f))
            prev_q, x, y = (a, b), e, f
        elif C == 'T':
            e, f = take(2)
            if rel:
                e, f = x + e, y + f
            ctrl = (x, y) if prev_q is None else (2 * x - prev_q[0], 2 * y - prev_q[1])
            cur += _bezier2((x, y), ctrl, (e, f))
            prev_q, x, y = ctrl, e, f
        elif C == 'A':
            rx, ry, rot, laf, sf, e, f = take(7)
            if rel:
                e, f = x + e, y + f
            cur += _arc_points(x, y, rx, ry, rot, laf, sf, e, f)
            x, y = e, f
            prev_c2 = prev_q = None
        else:
            raise ValueError('不支持的 path 命令：' + c)
        if C not in ('C', 'S'):
            prev_c2 = None
        if C not in ('Q', 'T'):
            prev_q = None

    if cur:
        contours.append(cur)
    return [c for c in contours if len(c) >= 2]


# --------------------------------------------------------------------------
# 形状图元 -> 轮廓
# --------------------------------------------------------------------------


def _ellipse_contour(cx, cy, rx, ry, steps=64):
    return [(cx + rx * math.cos(2 * math.pi * i / steps),
             cy + ry * math.sin(2 * math.pi * i / steps)) for i in range(steps)]


def _rect_contours(x, y, w, h, rx, ry):
    rx = min(rx, w / 2)
    ry = min(ry, h / 2)
    if rx <= 0 or ry <= 0:
        return [[(x, y), (x + w, y), (x + w, y + h), (x, y + h)]]
    pts = []
    for cx, cy, start in ((x + w - rx, y + ry, -90), (x + w - rx, y + h - ry, 0),
                          (x + rx, y + h - ry, 90), (x + rx, y + ry, 180)):
        for i in range(9):
            a = math.radians(start + 90 * i / 8)
            pts.append((cx + rx * math.cos(a), cy + ry * math.sin(a)))
    return [pts]


def _points_contour(text):
    nums = [float(v) for v in re.findall(r'[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?', text)]
    return list(zip(nums[0::2], nums[1::2]))


# --------------------------------------------------------------------------
# 变换
# --------------------------------------------------------------------------


def _mat_mul(a, b):
    return (a[0] * b[0] + a[2] * b[1], a[1] * b[0] + a[3] * b[1],
            a[0] * b[2] + a[2] * b[3], a[1] * b[2] + a[3] * b[3],
            a[0] * b[4] + a[2] * b[5] + a[4], a[1] * b[4] + a[3] * b[5] + a[5])


def parse_transform(text):
    m = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
    if not text:
        return m
    for name, args in re.findall(r'(\w+)\s*\(([^)]*)\)', text):
        v = [float(t) for t in re.findall(r'[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?', args)]
        if name == 'translate':
            t = (1, 0, 0, 1, v[0], v[1] if len(v) > 1 else 0)
        elif name == 'scale':
            sx = v[0]
            sy = v[1] if len(v) > 1 else sx
            t = (sx, 0, 0, sy, 0, 0)
        elif name == 'rotate':
            a = math.radians(v[0])
            ca, sa = math.cos(a), math.sin(a)
            t = (ca, sa, -sa, ca, 0, 0)
            if len(v) == 3:
                t = _mat_mul(_mat_mul((1, 0, 0, 1, v[1], v[2]), t), (1, 0, 0, 1, -v[1], -v[2]))
        elif name == 'matrix':
            t = tuple(v[:6])
        else:
            continue
        m = _mat_mul(m, t)
    return m


def _apply(m, p):
    return (m[0] * p[0] + m[2] * p[1] + m[4], m[1] * p[0] + m[3] * p[1] + m[5])


# --------------------------------------------------------------------------
# 扫描线填充
# --------------------------------------------------------------------------


def _fill_mask(contours, w, h, rule, mat, blur=0.0):
    """轮廓 -> L 掩膜（目标尺寸 w x h）。"""
    ss = 3
    W, H = w * ss, h * ss
    rows = np.arange(H, dtype=float) + 0.5
    xs0, ys0, xs1, ys1 = [], [], [], []
    for contour in contours:
        pts = [_apply(mat, p) for p in contour]
        pts = [(p[0] * ss, p[1] * ss) for p in pts]
        for i in range(len(pts)):
            a, b = pts[i], pts[(i + 1) % len(pts)]
            if a[1] == b[1]:
                continue
            xs0.append(a[0]); ys0.append(a[1])
            xs1.append(b[0]); ys1.append(b[1])
    if not xs0:
        return Image.new('L', (w, h), 0)

    x0 = np.array(xs0)[:, None]
    y0 = np.array(ys0)[:, None]
    x1 = np.array(xs1)[:, None]
    y1 = np.array(ys1)[:, None]
    dirs = np.where(y1 > y0, 1, -1).astype(np.int32)

    rows2 = rows[None, :]
    hit = ((y0 <= rows2) & (rows2 < y1)) | ((y1 <= rows2) & (rows2 < y0))
    with np.errstate(divide='ignore', invalid='ignore'):
        xcross = x0 + (rows2 - y0) * (x1 - x0) / (y1 - y0)
    xcross = np.where(hit, xcross, np.inf)

    order = np.argsort(xcross, axis=0)
    sorted_hit = np.take_along_axis(hit, order, axis=0)
    sorted_dir = np.take_along_axis(np.broadcast_to(dirs, hit.shape), order, axis=0)

    buf = bytearray(W * H)
    for r in range(H):
        xs = xcross[order[:, r], r]
        keep = np.isfinite(xs)
        if not keep.any():
            continue
        xs = xs[keep]
        ds = sorted_dir[keep, r]
        if rule == 'evenodd':
            inside = np.arange(1, len(xs) + 1) % 2 == 0
            starts = xs[0::2]
            ends = xs[1::2]
        else:
            wind = np.cumsum(ds)
            prev = np.concatenate(([0], wind[:-1])) if len(wind) else wind
            edges = ((prev == 0) & (wind != 0)) | ((prev != 0) & (wind == 0))
            pos = np.flatnonzero(edges)
            starts = xs[pos[0::2]]
            ends = xs[pos[1::2]]
        if len(starts) == 0:
            continue
        base = r * W
        for a, b in zip(starts, ends):
            ia = max(0, min(W - 1, int(math.ceil(a - 0.5))))
            ib = max(0, min(W - 1, int(math.floor(b - 0.5))))
            if ib >= ia:
                buf[base + ia:base + ib + 1] = b'\xff' * (ib - ia + 1)

    mask = Image.frombytes('L', (W, H), bytes(buf))
    return mask.resize((w, h), Image.BOX)


def _stroke_mask(contours, w, h, mat, width, cap, join):
    ss = 3
    W, H = w * ss, h * ss
    mask = Image.new('L', (W, H), 0)
    d = ImageDraw.Draw(mask)
    lw = max(1, int(round(width * ss)))
    for contour in contours:
        pts = [_apply(mat, p) for p in contour]
        pts = [(p[0] * ss, p[1] * ss) for p in pts]
        if len(pts) < 2:
            continue
        d.line(pts, fill=255, width=lw, joint='curve' if join == 'round' else None)
        if cap == 'round':
            r = lw / 2.0
            for p in (pts[0], pts[-1]):
                d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=255)
    return mask.resize((w, h), Image.BOX)


# --------------------------------------------------------------------------
# 元素解析与渲染
# --------------------------------------------------------------------------

_ELEM_RE = re.compile(
    r'</g\s*>|<(path|rect|circle|ellipse|polygon|polyline|line|g)\b([^>]*?)(/?)>', re.S)
_ATTR_RE = re.compile(r'([\w:-]+)\s*=\s*"([^"]*)"')

_NAMED = {
    'black': '#000000', 'white': '#ffffff', 'red': '#ff0000', 'green': '#008000',
    'blue': '#0000ff', 'orange': '#ffa500', 'yellow': '#ffff00', 'gray': '#808080',
    'grey': '#808080', 'silver': '#c0c0c0', 'navy': '#000080', 'teal': '#008080',
    'gold': '#ffd700', 'crimson': '#dc143c', 'tomato': '#ff6347',
}


def _parse_color(value, current):
    if not value or value in ('none', 'transparent'):
        return None
    v = value.strip()
    if v == 'currentColor':
        return current
    if v.startswith('#'):
        h = v[1:]
        if len(h) == 3:
            h = ''.join(ch * 2 for ch in h)
        if len(h) == 8:
            h = h[:6]
        if len(h) == 6:
            return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))
        return None
    m = re.match(r'rgba?\(([^)]*)\)', v)
    if m:
        parts = [p.strip() for p in re.split(r'[,\s/]+', m.group(1)) if p.strip()]
        try:
            vals = [float(p.rstrip('%')) for p in parts[:3]]
            if any('%' in p for p in parts[:3]):
                vals = [x * 255 / 100 for x in vals]
            return tuple(int(max(0, min(255, x))) for x in vals)
        except ValueError:
            return None
    return _parse_color(_NAMED.get(v.lower(), ''), current) if v.lower() in _NAMED else None


def _attrs(text):
    return {k: v for k, v in _ATTR_RE.findall(text)}


def _gradient_colors(body):
    """把 <linearGradient>/<radialGradient> 的色标取平均，作为渐变引用的近似纯色。

    只做图标够用的近似：不插值方向，只保证 url(#id) 填充不会整块丢失。
    """
    grads = {}
    for m in re.finditer(r'<(linear|radial)Gradient\b([^>]*)>(.*?)</\1Gradient>',
                         body, re.S):
        gid = _attrs(m.group(2)).get('id')
        if not gid:
            continue
        cols = [_parse_color(s, None)
                for s in re.findall(r'stop-color\s*=\s*"([^"]*)"', m.group(3))]
        cols = [c for c in cols if c]
        if cols:
            grads[gid] = tuple(sum(c[i] for c in cols) // len(cols) for i in range(3))
    return grads


def _resolve_color(value, current, grads):
    if value and value.strip().startswith('url('):
        text = value.strip()
        gid = text[text.find('#') + 1:text.find(')')].strip()
        return grads.get(gid)
    return _parse_color(value, current)


def render_svg_body(body, size, current_color=(0, 0, 0),
                    vb_w=24.0, vb_h=24.0, vb_x=0.0, vb_y=0.0, pad=0.0):
    """把 SVG 片段（Iconify 的 body）渲染成 size x size 的 RGBA 图像。"""
    scale = (size - pad * 2) / max(vb_w, vb_h)
    base_scale = (scale, scale)
    base = (base_scale[0], 0.0, 0.0, base_scale[1],
            pad - vb_x * base_scale[0], pad - vb_y * base_scale[1])

    img = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    stack = [((1.0, 0.0, 0.0, 1.0, 0.0, 0.0), current_color, None)]
    grads = _gradient_colors(body)
    for m in _ELEM_RE.finditer(body):
        if m.group(0).lstrip().startswith('</'):
            if len(stack) > 1:
                stack.pop()
            continue
        tag, raw = m.group(1), m.group(2)
        a = _attrs(raw)
        if tag == 'g':
            mat, color, _ = stack[-1]
            stack.append((_mat_mul(mat, parse_transform(a.get('transform'))),
                          _resolve_color(a.get('fill'), color, grads) or color, None))
            continue
        mat, color, _ = stack[-1]
        mat = _mat_mul(mat, parse_transform(a.get('transform')))
        mat = _mat_mul(base, mat)

        alpha = 1.0
        for key in ('opacity', 'fill-opacity'):
            try:
                alpha *= float(a.get(key, 1) or 1)
            except ValueError:
                pass
        alpha = max(0.0, min(1.0, alpha))

        fill = _resolve_color(a.get('fill'), color, grads)
        if 'fill' not in a and 'stroke' not in a:
            fill = color
        stroke = _resolve_color(a.get('stroke'), color, grads)
        rule = a.get('fill-rule', 'nonzero')
        sw = float(a.get('stroke-width', 1) or 1)
        cap = a.get('stroke-linecap', 'butt')
        join = a.get('stroke-linejoin', 'miter')

        if tag == 'path':
            contours = parse_path(a.get('d', ''))
        elif tag == 'rect':
            contours = _rect_contours(float(a.get('x', 0)), float(a.get('y', 0)),
                                      float(a.get('width', 0)), float(a.get('height', 0)),
                                      float(a.get('rx', 0) or 0), float(a.get('ry', 0) or 0))
        elif tag == 'circle':
            r = float(a.get('r', 0))
            contours = [_ellipse_contour(float(a.get('cx', 0)), float(a.get('cy', 0)), r, r)]
        elif tag == 'ellipse':
            contours = [_ellipse_contour(float(a.get('cx', 0)), float(a.get('cy', 0)),
                                         float(a.get('rx', 0)), float(a.get('ry', 0)))]
        elif tag in ('polygon', 'polyline'):
            contours = [_points_contour(a.get('points', ''))]
        elif tag == 'line':
            contours = [[(float(a.get('x1', 0)), float(a.get('y1', 0))),
                         (float(a.get('x2', 0)), float(a.get('y2', 0)))]]
        else:
            continue

        if fill is not None and contours:
            mask = _fill_mask(contours, size, size, rule, mat)
            if alpha < 1.0:
                mask = mask.point(lambda v: int(v * alpha))
            layer = Image.new('RGBA', (size, size), tuple(fill) + (255,))
            layer.putalpha(mask)
            img = Image.alpha_composite(img, layer)
        if stroke is not None and sw > 0 and contours:
            mask = _stroke_mask(contours, size, size, mat, sw, cap, join)
            if alpha < 1.0:
                mask = mask.point(lambda v: int(v * alpha))
            layer = Image.new('RGBA', (size, size), tuple(stroke) + (255,))
            layer.putalpha(mask)
            img = Image.alpha_composite(img, layer)
    return img


def render_svg_file(path, size, current_color=(0, 0, 0), pad=0.0):
    with open(path, 'r', encoding='utf-8') as f:
        text = f.read()
    head = re.search(r'<svg[^>]*>', text, re.S)
    if not head:
        raise ValueError('不是 SVG 文件：' + path)
    h = _attrs(head.group(0))
    vb = [float(v) for v in re.findall(r'[-+]?(?:\d*\.\d+|\d+\.?)(?:[eE][-+]?\d+)?',
                                       h.get('viewBox', '0 0 24 24'))]
    if len(vb) >= 4:
        vb_x, vb_y, vb_w, vb_h = vb[:4]
    else:
        vb_x, vb_y, vb_w, vb_h = 0.0, 0.0, 24.0, 24.0
    body = text[head.end():text.rfind('</svg>')]
    return render_svg_body(body, size, current_color, vb_w, vb_h, vb_x, vb_y, pad)
