// Exercise the Rust font loader used by COSMIC, including links and glyphs.
use std::{collections::BTreeSet, path::PathBuf, time::Instant};

fn main() {
    let start = Instant::now();
    let mut db = fontdb::Database::new();
    db.load_system_fonts();
    let elapsed = start.elapsed();
    let mut glyphs: BTreeSet<_> =
        "登录密码用户名语言输入法测试漢字あア한ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789•●★←→⏻✓⌨🙂🔒🌐\u{f007}\u{e001}"
            .chars()
            .collect();
    let mut names = BTreeSet::new();
    let mut paths = BTreeSet::new();
    for face in db.faces() {
        for family in &face.families {
            names.insert(family.0.as_str());
        }
        match &face.source {
            fontdb::Source::File(path) | fontdb::Source::SharedFile(path, _) => {
                paths.insert(path.canonicalize().unwrap());
            }
            _ => panic!("unexpected font source"),
        }
        if !glyphs.is_empty() {
            db.with_face_data(face.id, |data, index| {
                let font = ttf_parser::Face::parse(data, index).unwrap();
                glyphs.retain(|c| font.glyph_index(*c).is_none());
            });
        }
    }
    println!(
        "{} files, {} faces, {} families, load_system_fonts {:?}",
        paths.len(),
        db.len(),
        names.len(),
        elapsed
    );
    assert!(glyphs.is_empty(), "missing glyphs {glyphs:?}");
    for name in [
        "OPPO Sans",
        "Inter",
        "Inter Display",
        "Noto Sans CJK SC",
        "Noto Color Emoji",
        "FontAwesome",
        "GLYPHICONS Halflings",
    ] {
        assert!(names.contains(name), "no {name}");
    }
    let expected: BTreeSet<_> = std::env::args_os().skip(1).map(PathBuf::from).collect();
    assert_eq!(paths, expected);
}
