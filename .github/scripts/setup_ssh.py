#!/usr/bin/env python3
import base64, os, re, subprocess, tempfile, sys
def cands(s):
    out = []
    def add(n, d):
        if isinstance(d, str): d = d.encode()
        if d and len(d) < 20000: out.append((n, d))
    b = s.strip()
    if len(b) >= 2 and b[0] == b[-1] and b[0] in "\"'": b = b[1:-1]
    for n, x in [('raw', s.strip()), ('txt', b), ('esc', b.replace('\\r\\n', '\n').replace('\\n', '\n'))]:
        for m, t in [('', x), ('_nl', x.rstrip('\n') + '\n')]:
            add(n + m, t)
            try:
                dec = base64.b64decode(re.sub(r'\s+', '', t), validate=True)
                if dec.startswith(b'openssh-key-v1\x00'):
                    a = base64.b64encode(dec).decode()
                    aw = '\n'.join(a[i:i+70] for i in range(0, len(a), 70))
                    add(n + m + '_armor', '-----BEGIN OPENSSH PRIVATE KEY-----\n' + aw + '\n-----END OPENSSH PRIVATE KEY-----\n')
                add(n + m + '_b64', dec)
                add(n + m + '_b64nl', dec.rstrip(b'\n') + b'\n')
            except Exception: pass
        if 'PRIVATE KEY' in x:
            L = [l.strip() for l in x.splitlines() if l.strip()]
            H = [l for l in L if l.startswith('-----BEGIN')]
            F = [l for l in L if l.startswith('-----END')]
            if H and F:
                body = re.sub(r'[^A-Za-z0-9+/=]', '', ''.join(l for l in L if not l.startswith('-----') and not l.endswith('-----')))
                w = '\n'.join(body[i:i+70] for i in range(0, len(body), 70))
                add(n + '_rw', H[0] + '\n' + w + '\n' + F[0] + '\n')
    return out
win = None
for lab, s in [('B64', os.environ.get('KEY_B64', '')), ('RAW', os.environ.get('KEY_RAW', ''))]:
    if not s: continue
    for n, d in cands(s):
        fd, p = tempfile.mkstemp()
        os.write(fd, d); os.close(fd); os.chmod(p, 0o600)
        r = subprocess.run(['ssh-keygen', '-y', '-f', p], stdin=subprocess.DEVNULL, capture_output=True)
        os.unlink(p)
        if r.returncode == 0:
            win = (lab, n, d, r.stdout.decode().split()[0]); break
    if win: break
if not win:
    for lab, s in [('B64', os.environ.get('KEY_B64', '')), ('RAW', os.environ.get('KEY_RAW', ''))]:
        if not s: continue
        f = s.strip().splitlines()[0][:24] if s.strip() else ''
        h = ''.join(c for c in f if c.isalpha() or c in ' -_')
        try:
            dl = len(base64.b64decode(re.sub(r'\s+', '', s.strip()), validate=True))
        except Exception:
            dl = -1
        print('diag %s bytes=%d lines=%d escn=%d pem=%s head=%r b64dec=%d' % (lab, len(s), s.count(chr(10)) + 1, s.count(chr(92) + 'n'), 'PRIVATE KEY' in s, h[:16], dl))
    sys.exit('ssh key could not be parsed')
lab, n, d, kt = win
os.makedirs(os.path.expanduser('~/.ssh'), exist_ok=True)
p = os.path.expanduser('~/.ssh/id_ed25519')
with open(p, 'wb') as f:
    f.write(d if d.endswith(b'\n') else d + b'\n')
os.chmod(p, 0o600)
print('ssh key ok: %s %s %d bytes %s' % (lab, n, len(d), kt))
