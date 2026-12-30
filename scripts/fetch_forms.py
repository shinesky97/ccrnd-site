#!/usr/bin/env python3
"""자료실 법정 서식 내려받기·개정일 대조.

_data/forms.yml 의 각 서식에 대해 국가법령정보센터 원본(PDF, HWP)을
assets/files/forms/ 에 내려받고, PDF 안의 "<개정 ...>" 표기를 목록의 revised 와 대조한다.

  python3 scripts/fetch_forms.py            # 없는 파일만 내려받고 대조
  python3 scripts/fetch_forms.py --force    # 전부 다시 내려받고 대조
  python3 scripts/fetch_forms.py --check    # 내려받지 않고 저장된 PDF 로 대조만
"""
import re, subprocess, sys, time, pathlib, yaml

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "_data" / "forms.yml"
OUT = ROOT / "assets" / "files" / "forms"
URL = "https://www.law.go.kr/LSW/flDownload.do?flSeq={}"
MAGIC = {"pdf": b"%PDF", "hwp": b"\xd0\xcf\x11\xe0"}


def fetch(seq, dest, kind, force=False):
    """법령정보센터는 연속 요청을 끊으므로 사이를 두고 여러 번 시도한다."""
    if dest.exists() and not force:
        return ""
    tmp = dest.with_suffix(dest.suffix + ".tmp")
    for wait in (4, 15, 40, 90):
        time.sleep(wait)
        r = subprocess.run(["curl", "-sS", "-L", "-m", "90", "-o", str(tmp), URL.format(seq)], capture_output=True)
        if r.returncode == 0 and tmp.exists() and tmp.read_bytes()[:4].startswith(MAGIC[kind]):
            tmp.replace(dest)
            return ""
    if tmp.exists():
        tmp.unlink()
    return "내려받기 실패 또는 형식 불일치"


def revisions(pdf):
    txt = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True).stdout
    out = set()
    for y, m, d in re.findall(r"<\s*개정\s*(\d{4})\.\s*(\d{1,2})\.\s*(\d{1,2})\.?\s*>", txt):
        out.add("%s-%02d-%02d" % (y, int(m), int(d)))
    return out


def main():
    check_only = "--check" in sys.argv
    force = "--force" in sys.argv
    data = yaml.safe_load(DATA.read_text(encoding="utf8"))
    OUT.mkdir(parents=True, exist_ok=True)
    done, problems = {}, []
    for f in data["forms"]:
        key = f.get("file")
        if not key:
            continue
        if key not in done:
            errs = []
            if not check_only:
                for kind in ("pdf", "hwp"):
                    seq = f.get("fl_seq_" + kind)
                    if seq:
                        e = fetch(seq, OUT / ("%s.%s" % (key, kind)), kind, force)
                        if e:
                            errs.append("%s %s" % (kind, e))
            pdf = OUT / (key + ".pdf")
            done[key] = (revisions(pdf) if pdf.exists() else None, errs)
        revs, errs = done[key]
        for e in errs:
            problems.append("%s: %s" % (f["id"], e))
        if revs is None:
            problems.append("%s: PDF 없음" % f["id"])
        elif f.get("revised") and f["revised"] not in revs:
            problems.append("%s: 목록 개정일 %s 가 PDF 에 없음 (PDF: %s)" % (f["id"], f["revised"], ", ".join(sorted(revs)) or "표기 없음"))
        else:
            print("ok  %-48s %s  (파일 내 최신 표기 %s)" % (f["id"], f.get("revised"), max(revs) if revs else "-"))
    print("\n문제 %d건" % len(problems))
    for p in problems:
        print(" -", p)
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
