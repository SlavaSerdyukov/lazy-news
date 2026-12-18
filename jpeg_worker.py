"""One-shot Linux worker. Read one baseline JPEG and emit dimensions plus RGB."""
import ctypes
import resource
import struct
import sys

LIMIT = 2 * 1024 * 1024


def restrict():
    lib = ctypes.CDLL("libseccomp.so.2")
    lib.seccomp_init.restype = ctypes.c_void_p
    context = ctypes.c_void_p(lib.seccomp_init(0x00050001))  # Return EPERM on any unlisted syscall.
    if not context.value:
        raise RuntimeError()
    for name in b"read write close brk mmap munmap mremap mprotect madvise futex clock_gettime exit exit_group rt_sigreturn".split():
        number = lib.seccomp_syscall_resolve_name(name)
        if number < 0 or lib.seccomp_rule_add(context, 0x7fff0000, number, 0):
            raise RuntimeError()
    if lib.seccomp_load(context):
        raise RuntimeError()


def require(condition):
    if not condition:
        raise ValueError()


def check_exif(data):
    # Read only IFD0 orientation. Never follow metadata or thumbnail pointers.
    order = {b"II": "<", b"MM": ">"}[data[:2]]
    magic, offset = struct.unpack_from(order + "HI", data, 2)
    require(magic == 42 and offset >= 8)
    count, = struct.unpack_from(order + "H", data, offset)
    require(count <= 128 and offset + 6 + 12 * count <= len(data))
    for i in range(count):
        tag, kind, n, value = struct.unpack_from(order + "HHIH", data, offset + 2 + 12*i)
        if tag == 274:
            require((kind, n, value) == (3, 1, 1))


def baseline(data):
    require(data.startswith(b"\xff\xd8") and data.endswith(b"\xff\xd9"))
    pos, size, exif = 2, None, False
    for _ in range(64):
        prefix, marker, length = struct.unpack_from(">BBH", data, pos)
        require(prefix == 255 and length >= 2 and pos + length + 2 <= len(data))
        payload = data[pos+4:pos+2+length]
        pos += 2 + length
        if marker == 0xc0:
            require(size is None and length == 17)
            bits, h, w, channels = struct.unpack_from(">BHHB", payload)
            require(bits == 8 and channels == 3 and 0 < max(h,w) <= 2048 and 0 < h*w <= 4_000_000)
            size = h, w
        elif marker == 0xda:
            require(size and length == 12 and payload[0] == 3 and payload[-3:] == b"\0?\0")
            # Exactly one scan. No embedded frames, trailing bytes or restart markers.
            require(pos < len(data)-2 and b"\xff" not in data[pos:-2].replace(b"\xff\0", b""))
            return size
        elif marker == 0xe1 and payload.startswith(b"Exif\0\0"):
            require(not exif)
            check_exif(payload[6:])
            exif = True
        elif marker == 0xe2:
            require(payload.startswith(b"ICC_PROFILE\0"))
        elif marker == 0xe1:
            require(payload.startswith(b"http://ns.adobe.com/xap/1.0/\0"))
        else:
            require(marker in (0xdb, 0xc4, 0xe0, 0xed, 0xfe))
    raise ValueError()


def main():
    for key, limit in ((resource.RLIMIT_AS, 256 << 20), (resource.RLIMIT_CPU, 3),
                       (resource.RLIMIT_CORE, 0), (resource.RLIMIT_FSIZE, 3_000_008)):
        resource.setrlimit(key, (limit, limit))
    import numpy
    import simplejpeg
    require(simplejpeg.__version__ == "1.10.1" and numpy.__version__ == "2.5.5")
    restrict()
    data = sys.stdin.buffer.read(LIMIT + 1)
    require(len(data) <= LIMIT)
    h, w = baseline(data)
    height, width, mode, _ = simplejpeg.decode_jpeg_header(data, strict=True)
    require((height, width, mode) == (h, w, "YCbCr"))
    if sys.argv[1] == "half":
        require(h % 2 == 0 and w % 2 == 0)
        h, w = h // 2, w // 2
    require(h*w <= 1_000_000)
    pixels = simplejpeg.decode_jpeg(data, strict=True, min_height=h, min_width=w,
                                    min_factor=2 if sys.argv[1] == "half" else 1)
    require(pixels.shape == (h, w, 3) and pixels.nbytes == h*w*3)
    sys.stdout.buffer.write(struct.pack(">II", w, h) + pixels.tobytes())


if __name__ == "__main__":
    main()
