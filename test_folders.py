import io
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import chessdb
import folders
from archive import Archive, write_archive

ROOT = Path(__file__).resolve().parent


def tree(root):
    return {
        p.relative_to(root): p.read_bytes() if p.is_file() else None
        for p in root.rglob("*")
    }


class FolderTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.archive = self.root / "files.pgn"
        self.out = self.root / "restored"

    def cli(self, *args):
        subprocess.run([sys.executable, ROOT / "chessdb.py", *args], check=True)

    def test_project(self):
        source = ROOT / "src"
        self.cli("pack", source, self.archive)
        self.cli("unpack", self.archive, self.out)
        self.assertEqual(tree(source), tree(self.out))

    def test_add_and_replace(self):
        source = self.root / "project"
        (source / "empty").mkdir(parents=True)
        (source / "blank").touch()
        (source / "old").write_bytes(b"unchanged")
        self.cli("pack", source, self.archive)
        added = self.root / "add.pgn"
        new = self.root / "new"
        new.write_bytes(bytes(65536) + b"end")
        self.cli("update", self.archive, new, "sub/棋", added)
        replacement = self.root / "replacement.pgn"
        new.write_bytes(bytes(65536) + b"new")
        with patch("chessdb.encode", wraps=chessdb.encode) as encode:
            folders.update(added, new, "sub/棋", replacement)
        self.assertEqual(
            [c.args[0] for c in encode.call_args_list if "chunk_size" in c.kwargs],
            [b"new"],
        )
        with added.open("rb") as stream:
            self.assertEqual(Archive(stream).read("sub/棋"), bytes(65536) + b"end")
        self.cli("unpack", replacement, self.out)
        (source / "sub").mkdir()
        (source / "sub/棋").write_bytes(new.read_bytes())
        self.assertEqual(tree(source), tree(self.out))

    def test_unsafe_paths(self):
        for name in (
            "../out",
            "/absolute",
            "a/../out",
            "a//b",
            "a/./b",
            "C:/x",
            "a\\..\\x",
            "\x00",
            "\udcae\udcae/x",
            "nonempty/",
        ):
            with self.subTest(name=name):
                with self.archive.open("wb") as stream:
                    write_archive(stream, {name: b"data"})
                with self.assertRaises(ValueError):
                    folders.unpack(self.archive, self.out)
                self.assertFalse(self.out.exists())

    def test_symlinks_and_existing_outputs(self):
        source = self.root / "input"
        source.mkdir()
        link = source / "link"
        link.symlink_to(self.root)
        with self.assertRaises(ValueError):
            folders.pack(source, self.archive)
        self.assertFalse(self.archive.exists())
        link.unlink()
        folders.pack(source, self.archive)
        with self.assertRaises(FileExistsError):
            folders.pack(source, self.archive)
        self.out.symlink_to(source)
        with self.assertRaises(OSError):
            folders.unpack(self.archive, self.out)
        with self.assertRaises(OSError):
            folders.unpack(self.archive, self.out / "inside")
        self.assertEqual(tree(source), {})
        link.symlink_to(self.archive)
        with self.assertRaises(OSError):
            folders.update(self.archive, link, "file", self.root / "new.pgn")

    def test_conflict_and_corruption(self):
        stream = io.BytesIO()
        write_archive(stream, {"file": b"x", "file/child": b""})
        self.archive.write_bytes(stream.getvalue())
        with self.assertRaises(ValueError):
            folders.unpack(self.archive, self.out)
        self.assertFalse(self.out.exists())
        stream = io.BytesIO()
        write_archive(stream, {"file": b"x"})
        self.archive.write_bytes(stream.getvalue()[:-1] + b"!")
        dest = self.root / "new.pgn"
        with self.assertRaises(ValueError):
            folders.update(self.archive, ROOT / "README.md", "new", dest)
        self.assertFalse(dest.exists())
