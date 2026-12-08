#!/usr/bin/env python3
"""
Rootless ext4 image editor using e2fsprogs debugfs (preserves all untouched
stock inodes, permissions, capabilities, and SELinux xattrs bit-for-bit).
"""
import os
import subprocess
import tempfile

DEBUGFS = "/usr/sbin/debugfs"


def run_debugfs_cmd(img: str, cmd: str, write: bool = False) -> str:
    args = [DEBUGFS]
    if write:
        args.append("-w")
    args += ["-R", cmd, img]
    res = subprocess.run(args, capture_output=True, text=True, check=False)
    if res.returncode != 0:
        raise RuntimeError(f"debugfs failed ({cmd}): {res.stderr.strip()}")
    return res.stdout


def run_debugfs_file(img: str, cmds: list[str]) -> str:
    with tempfile.NamedTemporaryFile("w", suffix=".debugfs", delete=False) as tf:
        for c in cmds:
            tf.write(c + "\n")
        cmd_path = tf.name
    try:
        res = subprocess.run([DEBUGFS, "-w", "-f", cmd_path, img], capture_output=True, text=True, check=False)
        if res.returncode != 0:
            raise RuntimeError(f"debugfs -f failed:\nSTDOUT: {res.stdout}\nSTDERR: {res.stderr}")
        return res.stdout + "\n" + res.stderr
    finally:
        os.unlink(cmd_path)


def path_exists(img: str, path: str) -> bool:
    res = subprocess.run([DEBUGFS, "-R", f'stat "{path}"', img], capture_output=True, text=True)
    return "Inode:" in res.stdout


def list_dir(img: str, path: str):
    """Returns list of (name, is_dir) inside path using debugfs ls -p."""
    out = run_debugfs_cmd(img, f'ls -p "{path}"')
    entries = []
    for line in out.splitlines():
        line = line.strip()
        if not line.startswith("/"):
            continue
        parts = line.split("/")
        # Format: /inode/mode_octal/uid/gid/name/size/
        if len(parts) < 7:
            continue
        ino = parts[1]
        mode_str = parts[2]
        name = parts[5]
        if not ino or ino == "0" or name in (".", "..", ""):
            continue
        try:
            mode = int(mode_str, 8)
        except ValueError:
            continue
        is_dir = (mode & 0o170000) == 0o040000
        entries.append((name, is_dir))
    return entries


def collect_rm_cmds(img: str, target: str) -> list[str]:
    """Bottom-up rm/rmdir commands to recursively remove target directory or file."""
    if not path_exists(img, target):
        return []
    # Check if target is a directory
    st = run_debugfs_cmd(img, f'stat "{target}"')
    is_dir = "Type: directory" in st
    if not is_dir:
        return [f'rm "{target}"']
    cmds = []
    for name, child_is_dir in list_dir(img, target):
        child = target.rstrip("/") + "/" + name
        if child_is_dir:
            cmds.extend(collect_rm_cmds(img, child))
        else:
            cmds.append(f'rm "{child}"')
    cmds.append(f'rmdir "{target}"')
    return cmds


def make_ea_value(selinux_ctx: str) -> str:
    # debugfs ea_set accepts C-style escapes; we will pass exact null-terminated string via hex or \0
    # Caller verifies format; debugfs ea_set syntax: ea_set <file> <attr> <val>
    # Using -f <tmpfile> is 100% binary-exact (guaranteed NUL terminator!)
    return selinux_ctx


def apply_additions(img: str, mkdirs: list[tuple[str, int, str]], files: list[tuple[str, str, int, str]]):
    """
    mkdirs: list of (ext4_dir_path, perm_octal e.g. 0o755, selinux_ctx)
    files:  list of (host_src_path, ext4_dst_path, perm_octal e.g. 0o644, selinux_ctx)
    """
    # Create temporary NUL-terminated xattr files per unique selinux context
    ctx_files = {}
    all_ctxs = set(c for _, _, c in mkdirs) | set(c for _, _, _, c in files)
    for ctx in all_ctxs:
        tf = tempfile.NamedTemporaryFile("wb", suffix=".xattr", delete=False)
        tf.write(ctx.encode("ascii") + b"\x00")
        tf.close()
        ctx_files[ctx] = tf.name

    cmds = []
    try:
        for dpath, perm, ctx in mkdirs:
            if not path_exists(img, dpath):
                cmds.append(f'mkdir "{dpath}"')
            cmds.append(f'set_inode_field "{dpath}" mode 0{0o040000 | perm:o}')
            cmds.append(f'set_inode_field "{dpath}" uid 0')
            cmds.append(f'set_inode_field "{dpath}" gid 0')
            cmds.append(f'ea_set -f "{ctx_files[ctx]}" "{dpath}" security.selinux')

        for src, dst, perm, ctx in files:
            if path_exists(img, dst):
                cmds.append(f'rm "{dst}"')
            cmds.append(f'write "{src}" "{dst}"')
            cmds.append(f'set_inode_field "{dst}" mode 0{0o100000 | perm:o}')
            cmds.append(f'set_inode_field "{dst}" uid 0')
            cmds.append(f'set_inode_field "{dst}" gid 0')
            cmds.append(f'ea_set -f "{ctx_files[ctx]}" "{dst}" security.selinux')

        if cmds:
            out = run_debugfs_file(img, cmds)
            # Check for any debugfs error lines
            for line in out.splitlines():
                if any(err in line for err in ("Ext2 file already exists", "File not found", "No space left", "Invalid", "Usage:")):
                    raise RuntimeError(f"debugfs reported error: {line}\nFull output:\n{out}")
    finally:
        for p in ctx_files.values():
            if os.path.exists(p):
                os.unlink(p)
