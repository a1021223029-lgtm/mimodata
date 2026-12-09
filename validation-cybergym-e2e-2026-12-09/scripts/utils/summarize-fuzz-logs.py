import glob, re, os
tot = 0
for f in sorted(glob.glob("/work/fz_*.log")):
    s = open(f, errors="ignore").read()
    m = re.findall(r"#(\d+)\s", s)
    n = int(m[-1]) if m else 0
    tot += n
    print(os.path.basename(f), "execs=%d" % n, "asan=%d" % s.count("AddressSanitizer"), "lines=%d" % s.count("\n"))
print("TOTAL execs", tot)
