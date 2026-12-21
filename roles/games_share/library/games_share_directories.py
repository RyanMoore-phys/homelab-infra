#!/usr/bin/python
# SPDX-License-Identifier: MIT
"""Manage games share directories through file descriptors on Linux."""

import os
import stat
from contextlib import ExitStack

from ansible.module_utils.basic import AnsibleModule


DOCUMENTATION = """
module: games_share_directories
short_description: Manage games share directories without following links
description: Create the share and its directories with setgid mode 2775.
options:
  path:
    description: Absolute games share path.
    type: str
    required: true
  directories:
    description: Relative directory paths, with parents listed first.
    type: list
    elements: str
    required: true
  uid:
    description: Numeric share owner.
    type: int
    required: true
  gid:
    description: Numeric share group.
    type: int
    required: true
"""

FLAGS = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
MODE = 0o2775


def components(path):
    parts = path.split("/")
    if any(part in ("", ".", "..") for part in parts):
        raise ValueError(f"Invalid directory path: {path!r}")
    return parts


def ensure_directory(parts, share_depth, uid, gid, check_mode):
    changed = False
    with ExitStack() as stack:
        fd = os.open("/", FLAGS)
        stack.callback(os.close, fd)
        for depth, part in enumerate(parts, start=1):
            created = False
            try:
                child = os.open(part, FLAGS, dir_fd=fd)
            except FileNotFoundError:
                if depth < share_depth:
                    raise  # The administrator provides the share's parent.
                if check_mode:
                    return True
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                    created = True
                except FileExistsError:
                    pass  # A concurrent creator still has to pass the no-follow open.
                child = os.open(part, FLAGS, dir_fd=fd)
            stack.callback(os.close, child)
            fd = child

            if created or depth == len(parts):
                current = os.fstat(fd)
                owner_differs = (current.st_uid, current.st_gid) != (uid, gid)
                mode_differs = stat.S_IMODE(current.st_mode) != MODE
                if not check_mode:
                    if owner_differs:
                        os.fchown(fd, uid, gid)
                    if mode_differs or owner_differs:
                        # Changing ownership can clear the setgid bit.
                        os.fchmod(fd, MODE)
                changed |= created or owner_differs or mode_differs
    return changed


def main():
    module = AnsibleModule(
        argument_spec=dict(
            path=dict(type="str", required=True),
            directories=dict(type="list", elements="str", required=True),
            uid=dict(type="int", required=True),
            gid=dict(type="int", required=True),
        ),
        supports_check_mode=True,
    )
    path = module.params["path"]
    changes = []
    try:
        if not path.startswith("/"):
            raise ValueError("The games share path must be absolute")
        base = components(path[1:].rstrip("/"))
        paths = [base] + [base + components(item) for item in module.params["directories"]]
        for parts in paths:
            path = "/" + "/".join(parts)
            if ensure_directory(parts, len(base), module.params["uid"], module.params["gid"], module.check_mode):
                changes.append(path)
    except (OSError, ValueError) as exc:
        module.fail_json(msg=f"Cannot manage {path}: {exc}. Share paths must use real directories.")
    module.exit_json(changed=bool(changes), changed_paths=changes)


if __name__ == "__main__":
    main()
