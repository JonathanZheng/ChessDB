import io
import os
from pathlib import Path
import random
import resource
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

    def test_interruption_preserves_competing_file(self):
        source = self.root / "project"
        source.mkdir()

        def interrupt(stream, items):
            stream.write(b"partial")
            if self.archive.exists():
                self.archive.rename(self.root / "moved")
            self.archive.write_bytes(b"unrelated")
            raise KeyboardInterrupt

        with patch("folders.write_entries", side_effect=interrupt):
            with self.assertRaises(KeyboardInterrupt):
                folders.pack(source, self.archive)
        self.assertEqual(self.archive.read_bytes(), b"unrelated")
        self.assertEqual(set(self.root.iterdir()), {source, self.archive})

    def test_publish_never_overwrites(self):
        source = self.root / "project"
        source.mkdir()

        def compete(stream, items):
            stream.write(b"finished")
            self.archive.write_bytes(b"competing")

        with patch("folders.write_entries", side_effect=compete):
            with self.assertRaises(FileExistsError):
                folders.pack(source, self.archive)
        self.assertEqual(self.archive.read_bytes(), b"competing")
        self.assertEqual(set(self.root.iterdir()), {source, self.archive})

    def test_nested_destination(self):
        source = self.root / "Project"
        (source / "nested").mkdir(parents=True)
        for directory in (source, source / "nested"):
            with self.assertRaises(ValueError):
                folders.pack(source, directory / "self.pgn")
        self.assertEqual(tree(source), {Path("nested"): None})

    def test_case_alias_destination(self):
        source = self.root / "Project"
        (source / "nested").mkdir(parents=True)
        alias = self.root / "project"
        if not alias.exists():
            self.skipTest("Requires a case-insensitive volume")
        for directory in (alias, alias / "nested"):
            with self.assertRaises(ValueError):
                folders.pack(source, directory / "self.pgn")
        self.assertEqual(tree(source), {Path("nested"): None})


class SizeLimitTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.data = bytes(5000)
        self.source = self.root / "source"
        self.source.mkdir()
        (self.source / "a").write_bytes(self.data)
        (self.source / "b").write_bytes(b"xyz")
        self.archive = self.root / "files.pgn"
        folders.pack(self.source, self.archive)
        self.out = self.root / "out"
        self.before = set(self.root.iterdir())

    def cli(self, *args):
        command = [sys.executable, "-B", ROOT / "chessdb.py", *args]
        done = subprocess.run(command, stderr=subprocess.PIPE, text=True)
        return done.returncode, done.stderr

    def rejected(self, message, *args):
        code, error = self.cli(*args)
        self.assertEqual(code, 2)
        self.assertIn(message, error)
        self.assertEqual(set(self.root.iterdir()), self.before)

    def test_decode(self):
        pgn = self.root / "games.pgn"
        self.before.add(pgn)
        for size in (None, 2000):
            with self.subTest(chunk_size=size):
                pgn.write_bytes(chessdb.encode(self.data, chunk_size=size))
                self.rejected(
                    "exceeds size limit", "decode", pgn, self.out, "--max-size", "4999"
                )
                for limit in (["--max-size", "5000"], []):
                    self.assertEqual(self.cli("decode", pgn, self.out, *limit)[0], 0)
                    self.assertEqual(self.out.read_bytes(), self.data)
                    self.out.unlink()
        pgn.write_bytes(chessdb.encode(b""))
        self.assertEqual(self.cli("decode", pgn, self.out, "--max-size", "0")[0], 0)

    def test_unpack(self):
        args = ("unpack", self.archive, self.out, "--max-size")
        self.rejected("Total file size exceeds size limit", *args, "5002")
        self.rejected("Archive manifest exceeds size limit", *args, "10")
        self.assertEqual(self.cli(*args, "5003")[0], 0)
        self.assertEqual(tree(self.source), tree(self.out))

    def test_update(self):
        local = self.root / "local"
        local.write_bytes(bytes(10))
        self.before.add(local)
        for name, total in (("c", 5013), ("b", 5010)):
            with self.subTest(name):
                args = ("update", self.archive, local, name, self.out, "--max-size")
                self.rejected("Updated total file size", *args, str(total - 1))
                self.assertEqual(self.cli(*args, str(total))[0], 0)
                with self.out.open("rb") as stream:
                    Archive(stream, max_size=total)
                self.out.unlink()
        self.rejected(
            "Archive manifest exceeds size limit",
            "update", self.archive, local, "n" * 6000, self.out, "--max-size", "5100",
        )

    def test_limit_checked_before_records(self):
        with self.archive.open("rb") as stream:
            with patch("chessdb.decode_chunk", side_effect=AssertionError):
                with self.assertRaises(chessdb.SizeLimitError):
                    Archive(stream, max_size=5002)

    def test_invalid_values(self):
        for value in ("-1", "1.5", "1_000", "ten", ""):
            with self.subTest(value):
                self.rejected(
                    "expected a whole number of bytes",
                    "decode", self.archive, self.out, "--max-size", value,
                )


class SingleFileOutputTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = random.Random(7).randbytes(5000)
        self.plain = self.root / "plain"
        self.plain.write_bytes(self.data)
        self.pgn = self.root / "games.pgn"
        self.pgn.write_bytes(chessdb.encode(self.data))
        self.folder = self.root / "out"
        self.folder.mkdir()
        self.dest = self.folder / "result"
        self.cases = [
            ("encode", self.plain, self.pgn.read_bytes()),
            ("decode", self.pgn, self.data),
        ]

    def cli(self, *args, setup=None):
        command = [sys.executable, "-B", ROOT / "chessdb.py", *args]
        return subprocess.run(
            command, preexec_fn=setup, stderr=subprocess.PIPE
        ).returncode

    def test_failed_write_allows_retry(self):
        def limit():
            _, hard = resource.getrlimit(resource.RLIMIT_FSIZE)
            resource.setrlimit(resource.RLIMIT_FSIZE, (4096, hard))

        for command, source, expected in self.cases:
            with self.subTest(command):
                self.assertNotEqual(
                    self.cli(command, source, self.dest, setup=limit), 0
                )
                self.assertEqual(list(self.folder.iterdir()), [])
                self.assertEqual(self.cli(command, source, self.dest), 0)
                self.assertEqual(self.dest.read_bytes(), expected)
                self.dest.unlink()

    def test_existing_destination(self):
        self.dest.write_bytes(b"keep")
        for command, source, _ in self.cases:
            with self.subTest(command):
                self.assertNotEqual(self.cli(command, source, self.dest), 0)
                self.assertEqual(list(self.folder.iterdir()), [self.dest])
                self.assertEqual(self.dest.read_bytes(), b"keep")

    def test_symlinked_parent_and_umask(self):
        link = self.root / "link"
        link.symlink_to(self.folder, target_is_directory=True)
        for command, source, expected in self.cases:
            for mask, mode in ((0o022, 0o644), (0o077, 0o600)):
                with self.subTest(command=command, mask=mask):
                    done = self.cli(
                        command, source, link / "result", setup=lambda: os.umask(mask)
                    )
                    self.assertEqual(done, 0)
                    self.assertEqual(self.dest.read_bytes(), expected)
                    self.assertEqual(self.dest.stat().st_mode & 0o777, mode)
                    self.assertEqual(list(self.folder.iterdir()), [self.dest])
                    self.dest.unlink()

    def test_competing_file_and_interruption(self):
        link = os.link

        def compete(*args, **kwargs):
            self.dest.write_bytes(b"other")
            link(*args, **kwargs)

        with patch("folders.os.link", compete):
            with self.assertRaises(FileExistsError):
                folders.write_file(self.dest, self.data)
        self.assertEqual(self.dest.read_bytes(), b"other")
        self.assertEqual(list(self.folder.iterdir()), [self.dest])
        self.dest.unlink()
        with patch("folders.os.link", side_effect=KeyboardInterrupt):
            with self.assertRaises(KeyboardInterrupt):
                folders.write_file(self.dest, self.data)
        self.assertEqual(list(self.folder.iterdir()), [])
