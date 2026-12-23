#!/usr/bin/env python3
from pathlib import Path
p = Path('Bot/src/bot.rs')
s = p.read_text(encoding='utf-8')
old = '''        let lower = out.to_ascii_lowercase();
        let pos = match lower.find("archatehfarsisaz") {
            Some(p) => p,
            None => break,
        };'''
new = '''        let lower = out.to_ascii_lowercase();
        let (pos, token_len) = match (lower.find("archatehfarsisaz"), lower.find("archatechfarsisaz")) {
            (Some(a), Some(b)) => if a <= b { (a, "archatehfarsisaz".len()) } else { (b, "archatechfarsisaz".len()) },
            (Some(a), None) => (a, "archatehfarsisaz".len()),
            (None, Some(b)) => (b, "archatechfarsisaz".len()),
            (None, None) => break,
        };'''
assert s.count(old) == 1, s.count(old)
s = s.replace(old, new, 1)
old2 = '''        out.replace_range(pos..pos + "archatehfarsisaz".len(), "Archatech_farsisaz");'''
new2 = '''        out.replace_range(pos..pos + token_len, "Archatech_farsisaz");'''
assert s.count(old2) == 1, s.count(old2)
s = s.replace(old2, new2, 1)
p.write_text(s, encoding='utf-8')
print('channel handle fix applied')
