#!/bin/bash
# Managed by Ansible (gaming role). Moves a folder into a fixed-size file system
# of its own, one file, so whatever writes there can never fill this machine's
# disk (ADR-0012; Sunshine's folder, 2026-12-02). Run once, by the role, before
# the file system is mounted at the folder's path:
#   fixed-size-folder.sh <folder> <image file> <size in MB> <uid> <gid>
# 1. makes the file system and copies the folder's files into it, checked
#    byte for byte;
# 2. renames the old folder <folder>.before-fixed-size (root's only; delete it
#    by hand once the new one works) and leaves an empty mount point owned by
#    root, so nothing can write there while the file system is not mounted;
# 3. gives the image file its final name only when all of that worked.
# On any failure everything is put back as it was and the image is deleted.
set -euo pipefail
dir=${1:?folder} img=${2:?image file} mb=${3:?size in MB} uid=${4:?uid} gid=${5:?gid}
old="$dir.before-fixed-size"
[ ! -e "$img" ] || { echo "$img already exists" >&2; exit 1; }
[ ! -e "$old" ] || { echo "$old already exists" >&2; exit 1; }
tmp=$(mktemp -d "$dir.new.XXXXXX")
moved=

undo() {
  if mountpoint -q "$tmp"; then umount "$tmp"; fi
  rmdir "$tmp" 2>/dev/null || true
  if [ -n "$moved" ] && [ -d "$old" ] && [ ! -e "$img" ]; then
    rmdir "$dir" 2>/dev/null || true
    mv "$old" "$dir"
  fi
  rm -f "$img.part"
}
trap undo ERR

fallocate -l "${mb}M" "$img.part"
mkfs.ext4 -q -F -m 0 -L "$(basename "$dir")" "$img.part"
mount -o loop,nodev,nosuid,noexec "$img.part" "$tmp"
if [ -d "$dir" ]; then
  cp -a "$dir/." "$tmp/"
  diff -r -x lost+found "$dir" "$tmp" >/dev/null
fi
chown "$uid:$gid" "$tmp"
chmod 0700 "$tmp"
umount "$tmp"
rmdir "$tmp"

if [ -d "$dir" ]; then mv "$dir" "$old"; moved=1; fi
install -d -o root -g root -m 0755 "$dir"
mv "$img.part" "$img"
trap - ERR
if [ -n "$moved" ]; then chown root:root "$old"; chmod 0700 "$old"; fi
echo "moved $dir into $img (${mb} MB)"
