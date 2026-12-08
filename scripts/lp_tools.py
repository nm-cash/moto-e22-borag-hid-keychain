#!/usr/bin/env python3
"""
Pure-Python Android liblp v10.2 dynamic partition (super) unpacker & repacker.
Preserves exact stock geometry, header flags (virtual_ab_device), groups,
block devices, empty _b slots, and recomputes all liblp SHA-256 checksums.

Usage:
  lp_tools.py info   <super.img>
  lp_tools.py unpack <super.img> <out_dir>
  lp_tools.py repack <stock_super.img> <out_super.img> name=path [name=path ...]
"""
import hashlib
import os
import struct
import sys

LP_GEOMETRY_MAGIC = 0x616C4467
LP_HEADER_MAGIC = 0x414C5030
LP_GEOM_OFFSET = 4096
LP_GEOM_SIZE_PADDED = 4096
LP_METADATA_OFFSET = LP_GEOM_OFFSET + 2 * LP_GEOM_SIZE_PADDED  # 12288
SECTOR_SIZE = 512

GEOM_FMT = "<II32sIII"  # 52 bytes
HDR_CORE_FMT = "<IHH I 32s I 32s III III III III"  # 128 bytes
PART_FMT = "<36sIIII"    # 52 bytes
EXT_FMT = "<QIQI"        # 24 bytes
GRP_FMT = "<36sIQ"       # 48 bytes
BDEV_FMT = "<QIIQ36sI"   # 64 bytes


def sha256(b: bytes) -> bytes:
    return hashlib.sha256(b).digest()


def parse_geometry(buf: bytes):
    magic, struct_size, csum, max_sz, slot_cnt, blk_sz = struct.unpack_from(GEOM_FMT, buf, 0)
    if magic != LP_GEOMETRY_MAGIC:
        raise ValueError(f"Bad geometry magic: 0x{magic:08x}")
    raw = bytearray(buf[:struct_size])
    raw[8:40] = b"\x00" * 32
    if sha256(bytes(raw)) != csum:
        raise ValueError("Geometry SHA-256 mismatch")
    return {
        "struct_size": struct_size,
        "metadata_max_size": max_sz,
        "metadata_slot_count": slot_cnt,
        "logical_block_size": blk_sz,
        "raw": bytes(buf[:LP_GEOM_SIZE_PADDED]),
    }


def parse_metadata_slot(buf: bytes):
    fields = struct.unpack_from(HDR_CORE_FMT, buf, 0)
    magic, maj, minv, hdr_sz, hdr_csum, tbl_sz, tbl_csum = fields[:7]
    if magic != LP_HEADER_MAGIC:
        raise ValueError(f"Bad header magic: 0x{magic:08x}")
    p_off, p_num, p_esz = fields[7:10]
    e_off, e_num, e_esz = fields[10:13]
    g_off, g_num, g_esz = fields[13:16]
    b_off, b_num, b_esz = fields[16:19]

    hdr_bytes = bytearray(buf[:hdr_sz])
    hdr_bytes[12:44] = b"\x00" * 32
    if sha256(bytes(hdr_bytes)) != hdr_csum:
        raise ValueError("Header SHA-256 mismatch")

    tables = buf[hdr_sz:hdr_sz + tbl_sz]
    if sha256(tables) != tbl_csum:
        raise ValueError("Tables SHA-256 mismatch")

    flags = struct.unpack_from("<I", buf, 128)[0] if hdr_sz >= 132 else 0

    parts = []
    for i in range(p_num):
        name, attrs, fext, nexts, grp = struct.unpack_from(PART_FMT, tables, p_off + i * p_esz)
        parts.append({
            "name": name.split(b"\x00", 1)[0].decode("ascii"),
            "attributes": attrs,
            "first_extent_index": fext,
            "num_extents": nexts,
            "group_index": grp,
        })

    exts = []
    for i in range(e_num):
        nsec, ttype, tdata, tsrc = struct.unpack_from(EXT_FMT, tables, e_off + i * e_esz)
        exts.append({
            "num_sectors": nsec,
            "target_type": ttype,
            "target_data": tdata,
            "target_source": tsrc,
        })

    groups = []
    for i in range(g_num):
        name, gflags, maxsz = struct.unpack_from(GRP_FMT, tables, g_off + i * g_esz)
        groups.append({
            "name": name.split(b"\x00", 1)[0].decode("ascii"),
            "flags": gflags,
            "maximum_size": maxsz,
        })

    bdevs = []
    for i in range(b_num):
        fsec, align, aoff, sz, pname, bflags = struct.unpack_from(BDEV_FMT, tables, b_off + i * b_esz)
        bdevs.append({
            "first_logical_sector": fsec,
            "alignment": align,
            "alignment_offset": aoff,
            "size": sz,
            "partition_name": pname.split(b"\x00", 1)[0].decode("ascii"),
            "flags": bflags,
        })

    return {
        "major": maj, "minor": minv, "header_size": hdr_sz, "flags": flags,
        "raw_header_tail": bytes(buf[128:hdr_sz]),
        "parts": parts, "exts": exts, "groups": groups, "bdevs": bdevs,
    }


def build_metadata_slot(meta: dict, max_size: int) -> bytes:
    p_buf = b"".join(
        struct.pack(
            PART_FMT,
            p["name"].encode("ascii").ljust(36, b"\x00"),
            p["attributes"], p["first_extent_index"], p["num_extents"], p["group_index"]
        ) for p in meta["parts"]
    )
    e_buf = b"".join(
        struct.pack(
            EXT_FMT,
            e["num_sectors"], e["target_type"], e["target_data"], e["target_source"]
        ) for e in meta["exts"]
    )
    g_buf = b"".join(
        struct.pack(
            GRP_FMT,
            g["name"].encode("ascii").ljust(36, b"\x00"),
            g["flags"], g["maximum_size"]
        ) for g in meta["groups"]
    )
    b_buf = b"".join(
        struct.pack(
            BDEV_FMT,
            b["first_logical_sector"], b["alignment"], b["alignment_offset"],
            b["size"], b["partition_name"].encode("ascii").ljust(36, b"\x00"), b["flags"]
        ) for b in meta["bdevs"]
    )

    p_off = 0
    e_off = p_off + len(p_buf)
    g_off = e_off + len(e_buf)
    b_off = g_off + len(g_buf)
    tables = p_buf + e_buf + g_buf + b_buf
    tbl_csum = sha256(tables)

    hdr_sz = meta["header_size"]
    hdr_core = struct.pack(
        HDR_CORE_FMT,
        LP_HEADER_MAGIC, meta["major"], meta["minor"], hdr_sz,
        b"\x00" * 32, len(tables), tbl_csum,
        p_off, len(meta["parts"]), struct.calcsize(PART_FMT),
        e_off, len(meta["exts"]), struct.calcsize(EXT_FMT),
        g_off, len(meta["groups"]), struct.calcsize(GRP_FMT),
        b_off, len(meta["bdevs"]), struct.calcsize(BDEV_FMT),
    )
    hdr_full = bytearray(hdr_core + meta["raw_header_tail"])
    assert len(hdr_full) == hdr_sz
    hdr_full[12:44] = sha256(bytes(hdr_full))

    slot = bytes(hdr_full) + tables
    if len(slot) > max_size:
        raise ValueError(f"Metadata slot {len(slot)} exceeds max_size {max_size}")
    return slot.ljust(max_size, b"\x00")


def cmd_info(super_path):
    with open(super_path, "rb") as f:
        f.seek(LP_GEOM_OFFSET)
        geom = parse_geometry(f.read(LP_GEOM_SIZE_PADDED))
        f.seek(LP_METADATA_OFFSET)
        meta = parse_metadata_slot(f.read(geom["metadata_max_size"]))
    print(f"liblp v{meta['major']}.{meta['minor']} flags=0x{meta['flags']:x} "
          f"slots={geom['metadata_slot_count']} max_meta={geom['metadata_max_size']}")
    for b in meta["bdevs"]:
        print(f"  bdev {b['partition_name']}: size={b['size']} first_sec={b['first_logical_sector']} align={b['alignment']}")
    for g in meta["groups"]:
        print(f"  group {g['name']}: max_size={g['maximum_size']} flags=0x{g['flags']:x}")
    for p in meta["parts"]:
        exts = meta["exts"][p["first_extent_index"]:p["first_extent_index"] + p["num_extents"]]
        if exts:
            desc = ", ".join(f"{e['target_data']}..{e['target_data']+e['num_sectors']} ({e['num_sectors']*512} B)" for e in exts)
        else:
            desc = "(empty)"
        print(f"  part {p['name']:16s} grp={meta['groups'][p['group_index']]['name']:15s} {desc}")


def cmd_unpack(super_path, out_dir):
    os.makedirs(out_dir, exist_ok=True)
    with open(super_path, "rb") as f:
        f.seek(LP_GEOM_OFFSET)
        geom = parse_geometry(f.read(LP_GEOM_SIZE_PADDED))
        f.seek(LP_METADATA_OFFSET)
        meta = parse_metadata_slot(f.read(geom["metadata_max_size"]))
        for p in meta["parts"]:
            if p["num_extents"] == 0:
                continue
            out_path = os.path.join(out_dir, f"{p['name']}.img")
            print(f"[*] Unpacking {p['name']} -> {out_path}")
            with open(out_path, "wb") as out:
                for e in meta["exts"][p["first_extent_index"]:p["first_extent_index"] + p["num_extents"]]:
                    assert e["target_type"] == 0, "Only LINEAR extents supported"
                    f.seek(e["target_data"] * SECTOR_SIZE)
                    rem = e["num_sectors"] * SECTOR_SIZE
                    while rem > 0:
                        chunk = f.read(min(rem, 4 * 1024 * 1024))
                        if not chunk:
                            raise EOFError("Unexpected EOF reading super")
                        out.write(chunk)
                        rem -= len(chunk)


def align_up(val, align):
    return ((val + align - 1) // align) * align


def cmd_repack(stock_super, out_super, replacements):
    with open(stock_super, "rb") as f:
        f.seek(LP_GEOM_OFFSET)
        geom = parse_geometry(f.read(LP_GEOM_SIZE_PADDED))
        f.seek(LP_METADATA_OFFSET)
        meta = parse_metadata_slot(f.read(geom["metadata_max_size"]))

    bdev = meta["bdevs"][0]
    align_sectors = max(1, bdev["alignment"] // SECTOR_SIZE)  # 1 MiB = 2048 sectors
    cur_sector = bdev["first_logical_sector"]
    max_sectors = bdev["size"] // SECTOR_SIZE

    new_exts = []
    part_files = []  # (start_sector, file_path, byte_size)
    group_totals = {}

    for p in meta["parts"]:
        name = p["name"]
        if name in replacements:
            fpath = replacements[name]
            fsize = os.path.getsize(fpath)
            if fsize % SECTOR_SIZE != 0:
                raise ValueError(f"{fpath} size ({fsize}) not a multiple of 512")
            nsectors = fsize // SECTOR_SIZE
            cur_sector = align_up(cur_sector, align_sectors)
            if cur_sector + nsectors > max_sectors:
                raise ValueError(f"Super overflow on {name}: {cur_sector + nsectors} > {max_sectors}")
            p["first_extent_index"] = len(new_exts)
            p["num_extents"] = 1
            new_exts.append({
                "num_sectors": nsectors,
                "target_type": 0,
                "target_data": cur_sector,
                "target_source": 0,
            })
            part_files.append((cur_sector, fpath, fsize))
            gname = meta["groups"][p["group_index"]]["name"]
            group_totals[gname] = group_totals.get(gname, 0) + fsize
            cur_sector += nsectors
        else:
            p["first_extent_index"] = 0
            p["num_extents"] = 0

    for g in meta["groups"]:
        used = group_totals.get(g["name"], 0)
        if g["maximum_size"] > 0 and used > g["maximum_size"]:
            raise ValueError(f"Group {g['name']} overflow: {used} > {g['maximum_size']}")
        if used > 0:
            print(f"[+] Group {g['name']}: {used / (1024*1024):.1f} MiB / {g['maximum_size'] / (1024*1024):.1f} MiB")

    meta["exts"] = new_exts
    slot_bytes = build_metadata_slot(meta, geom["metadata_max_size"])
    # Verify our own freshly built metadata parses cleanly
    parse_metadata_slot(slot_bytes)

    total_bytes = align_up(cur_sector * SECTOR_SIZE, 4096)
    print(f"[*] Writing {out_super} (data end = {total_bytes / (1024*1024):.1f} MiB, super capacity = {bdev['size'] / (1024*1024):.1f} MiB)...")

    with open(out_super, "wb") as out:
        # 4096 zero pad + primary geom + backup geom
        out.write(b"\x00" * LP_GEOM_OFFSET)
        out.write(geom["raw"])
        out.write(geom["raw"])
        # Primary metadata slots (write slot 0, zero other slots)
        slot_cnt = geom["metadata_slot_count"]
        empty_slot = b"\x00" * geom["metadata_max_size"]
        for i in range(slot_cnt):
            out.write(slot_bytes if i == 0 else empty_slot)
        # Backup metadata slots
        for i in range(slot_cnt):
            out.write(slot_bytes if i == 0 else empty_slot)

        # Write partition images at exact target sectors
        for start_sec, fpath, fsize in part_files:
            out.seek(start_sec * SECTOR_SIZE)
            print(f"    writing {os.path.basename(fpath)} at sector {start_sec} ({fsize / (1024*1024):.2f} MiB)")
            with open(fpath, "rb") as src:
                while True:
                    chunk = src.read(4 * 1024 * 1024)
                    if not chunk:
                        break
                    out.write(chunk)
        # Ensure file ends on 4096-byte boundary (sparse-friendly)
        out.truncate(total_bytes)

    print("[+] Repack completed & self-verified.")


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)
    cmd = sys.argv[1]
    if cmd == "info":
        cmd_info(sys.argv[2])
    elif cmd == "unpack":
        cmd_unpack(sys.argv[2], sys.argv[3])
    elif cmd == "repack":
        repl = {}
        for kv in sys.argv[4:]:
            k, v = kv.split("=", 1)
            repl[k] = v
        cmd_repack(sys.argv[2], sys.argv[3], repl)
    else:
        raise ValueError(f"Unknown command: {cmd}")
