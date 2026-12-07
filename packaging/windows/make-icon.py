"""从源图生成 review.ico。

源图：.chk/icon-src.png（640x640 深蓝 K 线+放大镜）

关键（踩过的坑）：输出 **BMP(DIB)** 条目，不是 PNG 压缩条目。
PNG 条目的 ico 在 Windows 托盘上 GDI+ 能读出尺寸但画不出来，表现为图标空白。
DIB 格式最稳，maomao.ico 能用也是这个道理（虽然它是 PNG，但结构完整）。

用法：python make-icon.py <源图路径>
输出：同目录 review.ico
"""

import struct
import sys

SIZES = (16, 24, 32, 48, 64, 128, 256)


# ── 最小 PNG 解码（8bit RGB/RGBA，非隔行）──
def _decode_png(data):
    import zlib

    pos = 8
    w = h = 0
    bit_depth = color_type = 0
    idat = b""
    palette = None
    trns = None

    while pos < len(data):
        ln = struct.unpack(">I", data[pos:pos + 4])[0]
        typ = data[pos + 4:pos + 8]
        chunk = data[pos + 8:pos + 8 + ln]
        if typ == b"IHDR":
            w, h, bit_depth, color_type = struct.unpack(">IIBB", chunk[:10])
        elif typ == b"IDAT":
            idat += chunk
        elif typ == b"PLTE":
            palette = chunk
        elif typ == b"tRNS":
            trns = chunk
        elif typ == b"IEND":
            break
        pos += 12 + ln

    if bit_depth != 8:
        raise ValueError("只支持 8bit，实际 %d" % bit_depth)
    if color_type not in (2, 6, 3):
        raise ValueError("只支持 RGB/RGBA/调色板，实际 %d" % color_type)

    raw = zlib.decompress(idat)
    channels = {2: 3, 6: 4, 3: 1}[color_type]
    stride = w * channels

    out = bytearray()
    prev = bytearray(stride)
    p = 0
    for _ in range(h):
        f = raw[p]
        p += 1
        line = bytearray(raw[p:p + stride])
        p += stride
        if f == 1:
            for x in range(channels, stride):
                line[x] = (line[x] + line[x - channels]) & 0xFF
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif f == 3:
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                line[x] = (line[x] + ((a + prev[x]) >> 1)) & 0xFF
        elif f == 4:
            for x in range(stride):
                a = line[x - channels] if x >= channels else 0
                b = prev[x]
                c = prev[x - channels] if x >= channels else 0
                pp = a + b - c
                pa, pb, pc = abs(pp - a), abs(pp - b), abs(pp - c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 0xFF
        out += line
        prev = line

    # 统一成 RGBA
    pixels = []
    for i in range(w * h):
        if color_type == 6:
            r, g, b, a = out[i * 4:i * 4 + 4]
        elif color_type == 2:
            r, g, b = out[i * 3:i * 3 + 3]
            a = 255
        else:
            idx = out[i]
            r, g, b = palette[idx * 3:idx * 3 + 3]
            a = trns[idx] if trns and idx < len(trns) else 255
        pixels.append((r, g, b, a))

    return w, h, pixels


# ── 缩放（面积平均，保 alpha）──
def _resize(w, h, pixels, size):
    out = []
    for y in range(size):
        y0 = y * h // size
        y1 = max(y0 + 1, (y + 1) * h // size)
        for x in range(size):
            x0 = x * w // size
            x1 = max(x0 + 1, (x + 1) * w // size)
            rs = gs = bs = as_ = 0
            n = 0
            for yy in range(y0, y1):
                row = yy * w
                for xx in range(x0, x1):
                    r, g, b, a = pixels[row + xx]
                    # 按 alpha 加权，避免透明边缘发黑
                    rs += r * a
                    gs += g * a
                    bs += b * a
                    as_ += a
                    n += 1
            if as_ == 0:
                out.append((0, 0, 0, 0))
            else:
                out.append((rs // as_, gs // as_, bs // as_, as_ // n))
    return out


# ── DIB 打包 ──
def _dib(px, size):
    # BITMAPINFOHEADER: 40, width, height*2, planes, bitcount, compression,
    #                   sizeImage, xppm, yppm, clrUsed, clrImportant
    header = struct.pack("<IiiHHIIiiII", 40, size, size * 2, 1, 32, 0, 0, 0, 0, 0, 0)

    xor = bytearray()
    # DIB 行序从下往上
    for y in range(size - 1, -1, -1):
        for x in range(size):
            r, g, b, a = px[y * size + x]
            xor.extend((b, g, r, a))

    row_bytes = ((size + 31) // 32) * 4
    and_mask = bytes(row_bytes * size)
    return header + bytes(xor) + and_mask


def main():
    src = sys.argv[1] if len(sys.argv) > 1 else ".chk/icon-src.png"
    data = open(src, "rb").read()
    w, h, pixels = _decode_png(data)
    print("源图 %dx%d" % (w, h))

    blobs = []
    for s in SIZES:
        px = _resize(w, h, pixels, s)
        blobs.append((s, _dib(px, s)))

    header = struct.pack("<HHH", 0, 1, len(blobs))
    offset = 6 + 16 * len(blobs)
    entries = b""
    payload = b""
    for size, blob in blobs:
        dim = 0 if size >= 256 else size
        entries += struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(blob), offset)
        offset += len(blob)
        payload += blob

    out = header + entries + payload
    with open("review.ico", "wb") as f:
        f.write(out)
    print("review.ico: %d 字节, %d 尺寸 (BMP/DIB)" % (len(out), len(blobs)))


if __name__ == "__main__":
    main()
