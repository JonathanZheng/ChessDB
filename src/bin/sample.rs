use shakmaty::{Chess, Position, san::SanPlus};
fn main() {
    for limit in [usize::MAX, 16] {
        let start = std::time::Instant::now();
        let mut seed = 42u64;
        let mut bits = 0.;
        let mut fixed = 0;
        let mut count = 0;
        let mut san = String::new();
        let mut uci = String::new();
        let mut bin = vec![];
        for _ in 0..500 {
            let mut p = Chess::default();
            san.push_str("[Result \"*\"]\n\n");
            for i in 0..160 {
                let moves = p.legal_moves();
                let n = moves.len().min(limit);
                if n == 0 || p.is_insufficient_material() {
                    break;
                }
                seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1);
                let j = (seed >> 32) as usize % n;
                let m = moves[j];
                bits += (n as f64).log2();
                fixed += n.ilog2();
                count += 1;
                if i % 2 == 0 {
                    san += &format!("{}. ", i / 2 + 1)
                }
                uci += &format!("{} ", m.to_uci(shakmaty::CastlingMode::Standard));
                bin.push(j as u8);
                san += &format!("{} ", SanPlus::from_move_and_play_unchecked(&mut p, m));
            }
            san += "*\n\n";
            uci += "\n";
        }
        println!("{count} {bits} {fixed} {:?}", start.elapsed());
        for (name, data) in [
            ("san", san.as_bytes()),
            ("uci", uci.as_bytes()),
            ("bin", &bin),
        ] {
            std::fs::write(format!("target/{name}{limit}"), data).unwrap()
        }
    }
}
