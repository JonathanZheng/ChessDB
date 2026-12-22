use num_bigint::BigUint;
use num_traits::ToPrimitive;
use shakmaty::{
    Chess, Position,
    san::{SanPlus, Suffix},
};
use std::fmt::Write;

fn finished(board: &Chess, ply: usize) -> bool {
    ply == 160 || board.is_insufficient_material() || board.is_checkmate() || board.is_stalemate()
}

pub fn encode(data: &[u8]) -> String {
    let mut out = String::new();
    let mut board = Chess::default();
    let mut ply = 0;
    for chunk in data.chunks(64) {
        let mut value = BigUint::from_bytes_le(chunk);
        let mut product = BigUint::from(1u32);
        while product.bits() <= 512 {
            if ply == 0 {
                out.push_str("[Result \"*\"]\n\n");
            }
            let moves = board.legal_moves();
            let n = moves.len() as u32;
            let index = (&value % n).to_usize().unwrap();
            value /= n;
            product *= n;
            if ply % 2 == 0 {
                write!(out, "{}. ", ply / 2 + 1).unwrap();
            }
            let san = SanPlus::from_move_and_play_unchecked(&mut board, moves[index]);
            ply += 1;
            write!(out, "{san}{}", if ply % 8 == 0 { "\n" } else { " " }).unwrap();
            if finished(&board, ply) {
                out.push_str("*\n\n");
                board = Chess::default();
                ply = 0;
            }
        }
    }
    if ply != 0 {
        out.push_str("*\n\n");
    }
    out
}

pub fn decode(text: &str) -> Option<Vec<u8>> {
    let mut out = vec![];
    let mut value = BigUint::default();
    let mut product = BigUint::from(1u32);
    for game in text.strip_suffix("*\n\n")?.split("*\n\n") {
        let mut board = Chess::default();
        let mut tokens = game
            .strip_prefix("[Result \"*\"]\n\n")?
            .split_whitespace()
            .peekable();
        let mut ply = 0;
        while tokens.peek().is_some() {
            if ply % 2 == 0 && tokens.next()? != format!("{}.", ply / 2 + 1) {
                return None;
            }
            let san = tokens.next()?.parse::<SanPlus>().ok()?;
            let m = san.san.to_move(&board).ok()?;
            let moves = board.legal_moves();
            let index = moves.iter().position(|&x| x == m)?;
            value += &product * index as u32;
            product *= moves.len() as u32;
            board.play_unchecked(m);
            if san.suffix != Suffix::from_position(&board) {
                return None;
            }
            ply += 1;
            if product.bits() > 512 {
                if value.bits() > 512 {
                    return None;
                }
                let start = out.len();
                out.extend(value.to_bytes_le());
                out.resize(start + 64, 0);
                product = BigUint::from(1u32);
                value = BigUint::default();
            }
        }
    }
    (product == BigUint::from(1u32)).then_some(out)
}
