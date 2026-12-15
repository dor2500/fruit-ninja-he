import struct, json, sys
class R:
    def __init__(s,b,p=0): s.b=b; s.p=p
    def i32(s): v=struct.unpack_from("<i",s.b,s.p)[0]; s.p+=4; return v
    def align(s): s.p=(s.p+3)&~3
    def str(s):
        n=s.i32(); v=s.b[s.p:s.p+n].decode("utf-8"); s.p+=n; s.align(); return v
    def bytes_(s):
        n=s.i32(); v=s.b[s.p:s.p+n]; s.p+=n; s.align(); return v
def parse(b):
    r=R(b,0x1c); name=r.str()
    pre_start=r.p; r.p+=12; pre=b[pre_start:r.p]
    nterms=r.i32(); terms=[]
    for _ in range(nterms):
        t={}
        t["term"]=r.str(); t["type"]=r.i32()
        n=r.i32(); t["langs"]=[r.str() for _ in range(n)]
        t["flags"]=r.bytes_()
        n=r.i32(); t["touch"]=[r.str() for _ in range(n)]
        terms.append(t)
    return dict(name=name, header=b[:pre_start], pre=pre, terms=terms, tail_off=r.p)
if __name__=="__main__":
    b=open(sys.argv[1],"rb").read(); d=parse(b)
    print(d["name"], len(d["terms"]), "tail at", d["tail_off"], "of", len(b))
    tail=b[d["tail_off"]:]
    import binascii; print(binascii.hexlify(tail[:600]).decode())
    print(tail[:1200])
