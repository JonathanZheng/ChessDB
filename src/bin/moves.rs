use std::io::{self, Read, Write};
fn main() -> io::Result<()> {
    let mut input = vec![];
    io::stdin().read_to_end(&mut input)?;
    match std::env::args().nth(1).as_deref() {
        Some("encode") => io::stdout().write_all(chess_codec::encode(&input).as_bytes()),
        Some("decode") => io::stdout().write_all(
            &std::str::from_utf8(&input)
                .ok()
                .and_then(chess_codec::decode)
                .ok_or(io::ErrorKind::InvalidData)?,
        ),
        _ => Err(io::ErrorKind::InvalidInput.into()),
    }
}
