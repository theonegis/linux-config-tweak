// The four relative subpaths in Colloid's folder-wifi glyph run from the
// outermost arc down to the dot. Keep the icon's dimensions at every level.
pub fn glyph(level: usize) -> Vec<u8> {
    let source = include_str!("folder-wifi-symbolic.svg");
    if level >= 3 { return source.as_bytes().to_vec(); }
    let (prefix, tail) = source.split_once("<path d=\"").unwrap();
    let (d, suffix) = tail.split_once('"').unwrap();
    let parts: Vec<_> = d.split_inclusive('z').collect();
    assert_eq!(parts.len(), 4);
    // A closed SVG subpath leaves the current point at its origin.
    // Retain the initial relative moves so every arc stays registered.
    let mut start = String::new();
    let mut svg = String::from(prefix);
    for (idx, part) in parts.iter().enumerate() {
        let alpha = if idx + level >= 3 { "1" } else { "0.22" };
        svg.push_str(&format!("<path opacity=\"{alpha}\" d=\"{start}{part}\" fill=\"currentColor\"/>"));
        let end = part.find(['c','a']).unwrap();
        start.push_str(&part[..end]);
    }
    svg.push_str(&suffix[suffix.find("</svg>").unwrap()..]);
    svg.into_bytes()
}
#[cfg(test)]
mod tests {
    use super::*;
    #[test]
    fn levels() {
        for n in 0..=3 {
            let data = glyph(n);
            assert_eq!(String::from_utf8_lossy(&data).matches("opacity=\"0.22\"").count(),3-n);
            std::fs::write(format!("level-{n}.svg"),data).unwrap();
        }
    }
}
