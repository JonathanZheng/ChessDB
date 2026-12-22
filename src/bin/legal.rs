use shakmaty::{CastlingMode, Chess, Position, fen::Fen};
fn main() {
    for line in std::io::stdin().lines() {
        let board: Chess = line
            .unwrap()
            .parse::<Fen>()
            .unwrap()
            .into_position(CastlingMode::Standard)
            .unwrap();
        for m in board.legal_moves() {
            print!("{} ", m.to_uci(CastlingMode::Standard));
        }
        println!();
    }
}
