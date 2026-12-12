"""Offline maintenance. Stop app before rotate or restore; backup is online-safe."""
import argparse, getpass, os, sqlite3, secrets, sys
from pathlib import Path
from contextlib import closing
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from app import main
p=argparse.ArgumentParser();p.add_argument('command',choices=['backup','verify','rotate','restore']);p.add_argument('target');a=p.parse_args()
if a.command=='backup':
 src=Path(main.DB);dst=Path(a.target)
 if not src.is_file() or dst.exists():raise SystemExit('Source must exist; destination must not exist')
 dst.parent.mkdir(parents=True,exist_ok=True)
 fd=os.open(dst,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
 with closing(sqlite3.connect(src)) as c,closing(sqlite3.connect(dst)) as d:c.backup(d);assert d.execute('PRAGMA integrity_check').fetchone()[0]=='ok'
 print('Backup created and verified:',dst)
elif a.command=='verify':
 if not Path(a.target).is_file():raise SystemExit('Backup not found')
 with closing(sqlite3.connect(Path(a.target).resolve().as_uri()+'?mode=ro',uri=True)) as c:
  result=c.execute('PRAGMA integrity_check').fetchone()[0]
  if result!='ok':raise SystemExit(result)
 print('Integrity check passed')
elif a.command=='restore':
 src=Path(a.target);dst=Path(main.DB)
 if not src.is_file() or src.resolve()==dst.resolve():raise SystemExit('Provide a separate existing backup file')
 if input('Stop all application processes first. Type RESTORE to continue: ')!='RESTORE':raise SystemExit('Cancelled')
 if dst.exists():
  safety=dst.with_name(dst.name+'.pre-restore-'+secrets.token_hex(4))
  fd=os.open(safety,os.O_CREAT|os.O_EXCL|os.O_WRONLY,0o600);os.close(fd)
  with closing(sqlite3.connect(dst)) as c,closing(sqlite3.connect(safety)) as d:c.backup(d)
  print('Previous database preserved:',safety)
 dst.parent.mkdir(parents=True,exist_ok=True)
 with closing(sqlite3.connect(src.resolve().as_uri()+'?mode=ro',uri=True)) as c,closing(sqlite3.connect(dst)) as d,d:
  if c.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise SystemExit('Backup failed integrity check')
  c.backup(d);d.execute('DELETE FROM sessions')
 print('Restored; sessions revoked. Restart the application.')
else:
 if not Path(main.DB).is_file():raise SystemExit('Database not found')
 password=getpass.getpass('New password (12+ characters): ')
 if len(password)<12 or password!=getpass.getpass('Confirm: '):raise SystemExit('Password invalid or mismatch')
 with closing(main.connect()) as c,c:
  salt=secrets.token_hex(16);r=c.execute('UPDATE users SET salt=?,digest=? WHERE username=?',(salt,main.pw(password,salt),a.target))
  if not r.rowcount:raise SystemExit('User not found')
  c.execute('DELETE FROM sessions WHERE username=?',(a.target,))
 print('Password rotated; all sessions revoked')
