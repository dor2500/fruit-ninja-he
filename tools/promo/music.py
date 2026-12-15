import numpy as np, wave, sys
SR=44100; BPM=124; beat=60/BPM; bars=17; N=int(SR*beat*4*bars)
t=np.arange(N)/SR; out=np.zeros(N)
rng=np.random.default_rng(7)
def put(sig, at, g=1.0):
    i=int(at*SR); j=min(N,i+len(sig)); out[i:j]+=g*sig[:j-i]
def env(n, a=0.002, d=0.2):
    x=np.arange(n)/SR; return np.minimum(1,x/a)*np.exp(-x/d)
kick_n=int(0.35*SR); x=np.arange(kick_n)/SR
kick=np.sin(2*np.pi*(45*x+ (110/18)*(1-np.exp(-18*x))))*np.exp(-x/0.12)
clap=rng.normal(0,1,int(0.18*SR))*env(int(0.18*SR),0.001,0.05)
hat=np.diff(rng.normal(0,1,int(0.05*SR)+1))*env(int(0.05*SR),0.0005,0.012)
def saw(f,n): x=np.arange(n)/SR; return 2*((x*f)%1)-1
def lp(s,k=0.15):
    y=np.zeros_like(s); a=0
    for i,v in enumerate(s): a+=k*(v-a); y[i]=a
    return y
# Am - F - C - G
roots=[57,53,48,55]
mid=lambda m: 440*2**((m-69)/12)
chord={57:[0,3,7],53:[0,4,7],48:[0,4,7],55:[0,4,7]}
for b in range(bars):
    t0=b*4*beat; r=roots[b%4]
    intro = b<1
    for q in range(4):
        if not intro: put(kick,t0+q*beat,0.9)
        if q%2==1 and not intro: put(clap,t0+q*beat,0.35)
        for e in range(2): put(hat,t0+q*beat+e*beat/2+ (beat/2 if e==0 else 0)*0,0.18 if e else 0.08)
        # offbeat bass
        n=int(beat/2*SR*0.9); s=lp(saw(mid(r-12),n),0.08)*env(n,0.005,0.12)
        put(s,t0+q*beat+beat/2,0.45)
    # arp 16ths
    ch=chord[r]
    for s16 in range(16):
        m=r+12+ch[s16%3]+(12 if s16%8>=6 else 0)
        n=int(beat/4*SR); s=(saw(mid(m),n)*0.5+saw(mid(m)*1.006,n)*0.5)*env(n,0.003,0.07)
        put(lp(s,0.25),t0+s16*beat/4,0.16 if not intro else 0.22)
    # pad
    n=int(4*beat*SR)
    pad=sum(np.sin(2*np.pi*mid(r+c)*np.arange(n)/SR) for c in ch)/3
    put(pad*np.minimum(1,np.arange(n)/SR/0.3)*np.minimum(1,(n-np.arange(n))/SR/0.3),t0,0.10)
# riser into drop at bar 1 + final hit
fade=np.ones(N); tail=int(SR*2.5); fade[-tail:]=np.linspace(1,0,tail)
out*=fade; out/=np.abs(out).max()*1.1
st=np.stack([out,np.roll(out,int(0.004*SR))*0.95],1)
w=wave.open(sys.argv[1],'wb'); w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((st*32767).astype('<i2').tobytes()); w.close()
# slice whoosh
n=int(0.35*SR); x=np.arange(n)/SR
noise=rng.normal(0,1,n); f=np.zeros(n); a=0
for i in range(n):
    k=0.05+0.6*(i/n); a+=k*(noise[i]-a); f[i]=noise[i]-a
sw=f*np.sin(np.pi*np.minimum(1,x/0.35))**2*np.exp(-x/0.15)
sw+=0.3*np.sin(2*np.pi*(2400-3000*x)*x)*np.exp(-x/0.05)
sw/=np.abs(sw).max()*1.2
w=wave.open(sys.argv[2],'wb'); w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
w.writeframes((sw*32767).astype('<i2').tobytes()); w.close()
print(N/SR)
