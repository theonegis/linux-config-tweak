"""Colloid geometry. Only the opacity mask of a vector icon is rasterized."""
import ctypes as C
import io
import math
import re
import sys
from xml.dom import minidom

from PIL import Image

SIZE = 512
FILL = 56 / 64
MAX_BYTES = 8 << 20
MAX_PIXELS = 4096**2
TOLERANCE = 1.5 / SIZE


def _api(lib, name, result, *args):
    fn = getattr(lib, name)
    fn.restype, fn.argtypes = result, args
    return fn


def vector_alpha(data):
    """Render to an A8 mask using librsvg without a filesystem base URI."""
    return _render(data, False)


def vector_rgba(data):
    return _render(data, True)


def _render(data, color):
    r = C.CDLL('librsvg-2.so.2')
    c = C.CDLL('libcairo.so.2')
    ptr, num = C.c_void_p, C.c_int
    handle = _api(r, 'rsvg_handle_new_from_data', ptr, C.c_char_p, C.c_size_t, ptr)(
        data, len(data), None)
    if not handle:
        raise ValueError('无法解析 SVG')
    stride = SIZE * (4 if color else 1)
    buf = C.create_string_buffer(SIZE * stride)
    # CAIRO_FORMAT_A8 = 2. SIZE is a multiple of the 4-byte stride alignment.
    surface = _api(c, 'cairo_image_surface_create_for_data', ptr, ptr, num, num, num, num)(
        buf, 0 if color else 2, SIZE, SIZE, stride)
    ctx = _api(c, 'cairo_create', ptr, ptr)(surface)
    try:
        viewport = (C.c_double * 4)(0, 0, SIZE, SIZE)
        ok = _api(r, 'rsvg_handle_render_document', num, ptr, ptr, ptr, ptr)(
            handle, ctx, viewport, None)
        _api(c, 'cairo_surface_flush', None, ptr)(surface)
        if not ok:
            raise ValueError('无法渲染 SVG')
        if color:
            # Cairo ARGB32 is premultiplied, native byte order.
            mode = 'BGRa' if sys.byteorder == 'little' else 'aRGB'
            return Image.frombytes('RGBa', (SIZE, SIZE), buf.raw, 'raw', mode).convert('RGBA')
        return Image.frombytes('L', (SIZE, SIZE), buf.raw)
    finally:
        _api(c, 'cairo_destroy', None, ptr)(ctx)
        _api(c, 'cairo_surface_destroy', None, ptr)(surface)
        _api(r, 'g_object_unref', None, ptr)(handle)


def static_svg(data):
    text = data.decode('utf-8-sig')
    if re.search(r'<!DOCTYPE|<!ENTITY|<\?xml-stylesheet|@import|\x00', text, re.I):
        raise ValueError('SVG 有外部声明')
    doc = minidom.parseString(text)
    root = doc.documentElement
    if root.localName != 'svg' or root.namespaceURI != 'http://www.w3.org/2000/svg':
        raise ValueError('不是 SVG')
    for node in doc.getElementsByTagName('*'):
        if node.localName.lower() in ('script','foreignobject','animate','set','animatetransform','animatemotion'):
            raise ValueError('不支持动态 SVG')
        for attr in node.attributes.values():
            key, value = attr.localName.lower(), attr.value.strip()
            if key.startswith('on') or key == 'base':
                raise ValueError('SVG 存在动态属性')
            if key in ('href','src') and not (value.startswith('#') or re.match(
                    r'data:image/(?:png|jpeg|webp);base64,', value, re.I)):
                raise ValueError('SVG 引用了外部资源')
    xml = root.toxml()
    if re.search(r'''url\(\s*['"]?\s*(?![\s'"#])|@import''', xml, re.I):
        raise ValueError('SVG 使用外部样式资源')
    if not root.hasAttribute('viewBox'):
        def dimension(attr):
            v = root.getAttribute(attr).strip().removesuffix('px')
            if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)?', v) or not 0 < float(v) <= 1e6:
                raise ValueError('SVG 缺少有效尺寸')
            return v
        root.setAttribute('viewBox', '0 0 '+dimension('width')+' '+dimension('height'))
    root.setAttribute('width', str(SIZE))
    root.setAttribute('height', str(SIZE))
    return root.toxml(encoding='utf-8')


def geometry(alpha):
    # Transparent padding and faint shadows are deliberately excluded from measurement.
    box = alpha.point(lambda x: 255 if x >= 128 else 0).getbbox()
    if not box:
        raise ValueError('图标没有可测量主体')
    l, t, r, b = box
    w, h = alpha.size
    side = max(w, h)
    span = max(r - l, b - t)
    cx, cy = (l + r) / 2, (t + b) / 2
    if span < .075 * side:
        raise ValueError('主体过小，跳过')
    if w == h and max(abs(span / side - FILL), abs(cx - w/2) / side, abs(cy - h/2) / side) <= TOLERANCE:
        return None
    return cx, cy, span / FILL


def normalize(data, vector):
    if not data or len(data) > MAX_BYTES:
        raise ValueError('不支持的图标文件大小')
    if vector:
        inner = static_svg(data)
        where = geometry(vector_alpha(inner))
        if not where:
            return b''
        x, y, side = where
        # The outer square changes only the viewport. Keep the original paths,
        # gradients, clip paths, masks and references in their own coordinate system.
        result = (f'<svg xmlns="http://www.w3.org/2000/svg" width="64" height="64" '
                  f'viewBox="{x-side/2:.7f} {y-side/2:.7f} {side:.7f} {side:.7f}">'
                  ).encode() + inner + b'</svg>'
        if geometry(vector_alpha(result)):
            raise ValueError('SVG 复测不合格')
        return result
    with Image.open(io.BytesIO(data), formats=['PNG','JPEG','WEBP','ICO','BMP','XPM']) as original:
        if math.prod(original.size) > MAX_PIXELS or getattr(original, 'is_animated', False):
            raise ValueError('跳过超大或动态图标')
        image = original.convert('RGBA')
    where = geometry(image.getchannel('A'))
    if not where:
        return b''
    cx, cy, side = where
    # Crop only the empty margins first to bound memory use on heavily padded icons.
    left, top = math.floor(cx-side/2), math.floor(cy-side/2)
    crop = image.crop((left, top, math.ceil(cx+side/2), math.ceil(cy+side/2)))
    box = (cx-side/2-left, cy-side/2-top, cx+side/2-left, cy+side/2-top)
    result = crop.resize((SIZE, SIZE), Image.Resampling.LANCZOS, box=box)
    if geometry(result.getchannel('A')):
        raise ValueError('位图复测不合格')
    stream = io.BytesIO()
    result.save(stream, format='PNG')
    return stream.getvalue()


if __name__ == '__main__':
    # Run parsers in a bounded child. A bad icon must not terminate the scanner.
    import resource
    resource.setrlimit(resource.RLIMIT_AS, (768 << 20, 768 << 20))
    resource.setrlimit(resource.RLIMIT_CPU, (6, 6))
    try:
        sys.stdout.buffer.write(normalize(sys.stdin.buffer.read(MAX_BYTES+1), sys.argv[1]=='svg'))
    except Exception as exc:
        sys.exit(str(exc)[:120])
