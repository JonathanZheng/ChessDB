import unittest, random, subprocess, io
import chess, chess.pgn
from chessdb import encode, decode, ENGINE


class Codec(unittest.TestCase):
    def test_roundtrip(self):
        for data in [
            b"",
            b"\0",
            b"\xff",
            bytes(range(256)),
            bytes(1000000),
            b"\xff" * 1000000,
            random.Random(9).randbytes(1000000),
        ]:
            self.assertEqual(decode(encode(data)), data)

    def test_hook(self):
        reverse = lambda x: x[::-1]
        archive = encode(b"hello", seal=reverse)
        with self.assertRaises(ValueError):
            decode(archive)
        self.assertEqual(decode(archive, unseal=reverse), b"hello")

    def test_order(self):
        pgn = encode(random.Random(8).randbytes(4096))
        games = pgn.split(b"*\n\n")
        games[1], games[2] = games[2], games[1]
        for bad in [
            pgn[:-1],
            pgn + b"x",
            b"*\n\n".join(games),
            pgn.replace(b"1.", b"2.", 1),
        ]:
            with self.assertRaises(ValueError):
                decode(bad)
        stream = io.StringIO(pgn.decode())
        while game := chess.pgn.read_game(stream):
            self.assertFalse(game.errors)

    def test_legal(self):
        positions = [
            "r3k2r/8/8/8/8/8/8/R3K2R w KQkq - 0 1",
            "4k3/8/8/3pP3/8/8/8/4K3 w - d6 0 2",
            "4k3/P7/8/8/8/8/8/4K3 w - - 0 1",
            "k3r3/8/8/8/8/8/4R3/4K3 w - - 0 1",
        ]
        rng = random.Random(17)
        for _ in range(100):
            board = chess.Board()
            for _ in range(160):
                positions.append(board.fen())
                moves = list(board.legal_moves)
                if not moves:
                    break
                board.push(rng.choice(moves))
        result = subprocess.check_output(
            [ENGINE.with_name("legal")], input="\n".join(positions), text=True
        )
        for fen, line in zip(positions, result.splitlines(), strict=True):
            self.assertEqual(
                set(line.split()), {m.uci() for m in chess.Board(fen).legal_moves}, fen
            )
