fn head(xs: &[u8], n: usize) -> &[u8] {
    &xs[0..(n + 1).min(xs.len())]
}
