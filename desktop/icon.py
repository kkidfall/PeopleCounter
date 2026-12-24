"""A small local two-way arrow mark in the dashboard colors."""
import struct
import zlib


def png(n):
    def chunk(key, data):
        return struct.pack('>I', len(data)) + key + data + struct.pack('>I', zlib.crc32(key+data))
    def pixel(x,y):
        if max(abs(x-32)-18,0)**2 + max(abs(y-32)-18,0)**2 > 14**2:
            return b'\0\0\0\0'
        if y > 32:
            x, y, color = 64-x, 64-y, b'\xff\xc6\x80\xff'
        else:
            color = b'\x84\xea\xd3\xff'
        if (13 <= x <= 47 and 18 <= y <= 24) or (abs(x+abs(y-21)-51) <= 4 and abs(y-21) <= 10):
            return color
        return b'\x13\x30\x39\xff'
    raw = b''.join(b'\0'+b''.join(pixel((x+.5)*64/n,(y+.5)*64/n) for x in range(n)) for y in range(n))
    return (b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',n,n,8,6,0,0,0))
            +chunk(b'IDAT',zlib.compress(raw))+chunk(b'IEND',b''))


def icon(system):
    image = png(256)
    if system == 'windows':
        return struct.pack('<HHHBBBBHHII',0,1,1,0,0,0,0,1,32,len(image),22)+image
    if system == 'mac':
        data = b''
        for kind, n in ((b'ic07',128),(b'ic08',256),(b'ic09',512)):
            block = image if n == 256 else png(n)
            data += kind+struct.pack('>I',8+len(block))+block
        return b'icns'+struct.pack('>I',8+len(data))+data
    return image
