"""POSIX folder operations and safe output files for ChessDB."""

from contextlib import contextmanager
import os
import secrets
import stat
import sys
import unicodedata

from archive import Archive, check_size, write_entries


def _parts(name):
    name.encode("utf-8")  # Reject surrogate escapes before filesystem conversion.
    parts = name.removesuffix("/").split("/")
    if any(p in ("", ".", "..") or any(c in p for c in "\\\x00:") for p in parts):
        raise ValueError(f"Unsafe archive path {name!r}")
    return parts


def _validate(names):
    seen = {}
    for name in names:
        parts = _parts(name)
        key = ()
        for i, part in enumerate(parts):
            key += (unicodedata.normalize("NFD", part).casefold(),)
            directory = i < len(parts) - 1 or name.endswith("/")
            if seen.setdefault(key, (part, directory)) != (part, directory):
                raise ValueError(f"Conflicting archive path {name!r}")


@contextmanager
def _directory(parts, *, parent=None, create=False):
    """Walk one component at a time, refusing symlinks even on a name swap."""
    # macOS exposes these system directories through symlinks, including TMPDIR.
    if sys.platform == "darwin" and parent is None and len(parts) >= 2:
        if parts[0] == "/" and parts[1] in ("tmp", "var", "etc"):
            parts = ("/", "private", *parts[1:])
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    fd = os.open(".", flags, dir_fd=parent)
    try:
        for part in parts:
            if create:
                try:
                    os.mkdir(part, 0o700, dir_fd=fd)
                except FileExistsError:
                    pass
            child = os.open(part, flags, dir_fd=fd)
            os.close(fd)
            fd = child
        yield fd
    finally:
        os.close(fd)


@contextmanager
def _input(parent, name):
    fd = os.open(name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
    with os.fdopen(fd, "rb") as stream:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ValueError(f"Expected a regular file: {name!r}")
        yield stream


def _read(parent, name):
    with _input(parent, name) as stream:
        return stream.read()


def _walk(fd, prefix=""):
    names = sorted(os.listdir(fd))
    if prefix and not names:
        yield prefix, b""
    for name in names:
        path = prefix + name
        _parts(path)
        mode = os.stat(name, dir_fd=fd, follow_symlinks=False).st_mode
        if stat.S_ISDIR(mode):
            with _directory([name], parent=fd) as child:
                yield from _walk(child, path + "/")
        elif stat.S_ISREG(mode):
            yield path, _read(fd, name)
        else:
            raise ValueError(f"Unsupported file or symlink {path!r}")


def _check_outside(root, parent):
    """Compare directory identities, including case and normalization aliases."""
    source = os.fstat(root)
    current = os.dup(parent)
    try:
        while True:
            here = os.fstat(current)
            if os.path.samestat(here, source):
                raise ValueError("Write the archive outside the source folder")
            ancestor = os.open("..", os.O_RDONLY | os.O_DIRECTORY, dir_fd=current)
            os.close(current)
            current = ancestor
            if os.path.samestat(here, os.fstat(current)):
                return
    finally:
        os.close(current)


@contextmanager
def _output(path, *, root=None):
    with _directory(path.parent.parts) as parent:
        if root is not None:
            _check_outside(root, parent)
        with _staged(parent, path.name) as stream:
            yield stream


@contextmanager
def _staged(parent, name, mode=0o600):
    """Write privately inside parent, then publish the finished file as name."""
    stage = ".chessdb-" + secrets.token_hex(16)
    os.mkdir(stage, 0o700, dir_fd=parent)
    try:
        with _directory([stage], parent=parent) as private:
            flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
            fd = os.open("archive", flags, mode, dir_fd=private)
            try:
                with os.fdopen(fd, "wb") as stream:
                    yield stream
                # A hard link publishes the closed file only if the name is free.
                os.link("archive", name, src_dir_fd=private, dst_dir_fd=parent)
            finally:
                os.unlink("archive", dir_fd=private)
    finally:
        os.rmdir(stage, dir_fd=parent)


def write_file(path, data):
    """Publish a complete new file. Unlike folder output, follow parent symlinks."""
    parent = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        with _staged(parent, path.name, 0o666) as stream:
            stream.write(data)
    finally:
        os.close(parent)


def pack(source, destination):
    with _directory(source.parts) as root, _output(destination, root=root) as stream:

        def items():
            names = []
            for name, data in _walk(root):
                names.append(name)
                yield name, data
            _validate(names)

        write_entries(stream, items())


def _check_entries(archive):
    _validate(archive.entries)
    for name, entry in archive.entries.items():
        if name.endswith("/"):
            if entry.size:
                raise ValueError(f"Unexpected directory data for {name!r}")
            archive.read(name)


def update(source, file, name, destination, *, max_size=None):
    if name.endswith("/"):
        raise ValueError("Expected a file path")
    with _directory(source.parent.parts) as base, _input(base, source.name) as stream:
        archive = Archive(stream, max_size)
        _check_entries(archive)
        _validate([*archive.entries, name])
        with _directory(file.parent.parts) as parent:
            data = _read(parent, file.name)
        # The new archive must open under the same limit as the old one.
        kept = sum(e.size for path, e in archive.entries.items() if path != name)
        check_size("Updated total file size", kept + len(data), max_size)
        with _output(destination) as output:
            write_entries(
                output, [(name, data)], previous=archive, max_manifest=max_size
            )


def unpack(source, destination, *, max_size=None):
    with _directory(source.parent.parts) as base, _input(base, source.name) as stream:
        archive = Archive(stream, max_size)
        _check_entries(archive)
        with _directory(destination.parent.parts) as parent:
            os.mkdir(destination.name, 0o700, dir_fd=parent)
            with _directory([destination.name], parent=parent) as root:
                for name in archive.entries:
                    parts = _parts(name)
                    if name.endswith("/"):
                        with _directory(parts, parent=root, create=True):
                            continue
                    with _directory(parts[:-1], parent=root, create=True) as folder:
                        data = archive.read(name)
                        flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW
                        fd = os.open(parts[-1], flags, 0o600, dir_fd=folder)
                        with os.fdopen(fd, "wb") as output:
                            output.write(data)
