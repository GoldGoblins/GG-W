"""Rebuild Logiklabb's local conditioned cosmic web, without any downloads.

Inputs are the existing GG survey, 2MRS, WMAP9 and Planck PR4 MV. Coordinates
are comoving ICRS. The output is a *model* with an explicit data-support
channel. See SURVEY-CREDITS.md for resolution, assumptions and validation.
"""
import base64
import gzip
import json
import math
from pathlib import Path
import struct
import time

import numpy as np

ENGINE = Path(__file__).resolve().parents[2] / "qml/components/engine"
GL = np.array([[-.05487556,-.87343709,-.48383502],[.49410943,-.44482963,.74698224],
               [-.86766615,-.19807637,.45598378]])
OM, OB, H, NS, SIG8 = .315, .0493, .674, .965, .811
C = 299792.458
MPC = 3.261563777e6  # light-years
A = np.geomspace(1/1101, 1, 26000)
OR = 9.2e-5
DA = C/(100*H) / np.sqrt(OR+OM*A+(1-OM-OR)*A**4)
CHI = np.r_[0., np.cumsum((.5*(DA[1:]+DA[:-1])*np.diff(A))[::-1])]
N = 80
SHAPE = (N,)*3
EXTENTS = [46.5e9/8**i for i in range(4)]  # exact, nested 8³ subcells


def module_data(module, key):
    text = (ENGINE / f"RelationCloud{module}.js").read_text(encoding="utf-8")
    value = text.split('export const '+key+'=',1)[1]
    return base64.b64decode(value[1:].split(value[0],1)[0])


def read_ledger():
    """Unpack the (angular cell, radial bin) counts. Reinsert direct DESI
    spectra once, with their own z even when linked to another catalogue."""
    b = gzip.decompress((ENGINE/'RelationCloudSurvey.bin').read_bytes())
    version, n, _, root, m = struct.unpack_from('<4s4I',b)
    assert version==b'GGS6'
    stars = np.frombuffer(b,dtype='<f4',count=7*n,offset=20).reshape(-1,7)
    start = 20+28*n
    flags = np.frombuffer(b,dtype='<u4',count=m,offset=start)
    src = (flags>>24)&127
    kind = stars[:,5].view('<u4')&255
    rows = root+(flags&0xffffff)
    z = np.frombuffer(b,dtype='<f4',count=m,offset=start+12*m)
    ptr = start+20*m
    lat, depth = struct.unpack_from('<II',b,ptr)
    assert depth==130
    plane = np.frombuffer(b,dtype='u1',offset=ptr+8,count=lat**2*4*depth).reshape(2,depth,-1)
    counts = plane[0].astype('i4')+256*plane[1].astype('i4')
    counts = counts.reshape(depth,lat//4,lat//2,4,4).transpose(0,1,3,2,4).reshape(depth,lat,2*lat)
    # Match the original H(z) in extend_distance_atlas for index recovery.
    take = (src==2)&((kind[rows]==9)|(z>.001))
    r = stars[rows[take],:3].astype(float)
    lon, dec = sky(r.T)
    zz = np.linspace(0,7,140001)
    d = (MPC*C/(100*H))/np.sqrt(OM*(1+zz)**3+1-OM)
    r = np.interp(z[take],zz,np.r_[0.,np.cumsum((d[1:]+d[:-1])*.5*np.diff(zz))])
    shell = np.where(kind[rows[take]]==9,64+np.minimum(47,(r/(32e9/48)).astype(int)),
                     np.minimum(63,(r/2.5e8).astype(int)))
    np.add.at(counts,(shell,((dec+90)*lat/180).astype(int),(lon*lat/180).astype(int)),1)
    assert counts.sum()-len(shell)+np.count_nonzero((src==2)|(src==5))==20415123
    print('DESI radial entries',counts[:112].sum(),'direct',len(shell))
    cf = stars[rows[src==1],:3].astype(float)/MPC
    local = np.frombuffer(module_data("LocalGalaxies","census"),
                          dtype=[('ra','<i4'),('dec','<i4'),('cz','<i4'),('err','<i2'),('id','S16')])
    xyz = rays(local['ra']*1e-5, local['dec']*1e-5)
    dipole = 369.82*GL.T@rays(264.021,48.253)
    beta = dipole@xyz/C
    corrected = (1+local['cz']/C)*(1+beta)/math.sqrt(1-(369.82/C)**2)-1
    use = (corrected>0)&(corrected<.12)&(local['cz']>-2000)
    near = xyz[:,use]*np.interp(corrected[use],1/A[::-1]-1,CHI)
    print('2MRS usable after CMB transformation',near.shape[1],'CF4',len(cf))
    return counts[:112], near, cf.T


def rays(lon,lat):
    a,d = np.broadcast_arrays(np.radians(lon),np.radians(lat))
    return np.array([np.cos(a)*np.cos(d),np.sin(a)*np.cos(d),np.sin(d)])


def sky(xyz):
    x,y,z = xyz
    return np.degrees(np.arctan2(y,x))%360,np.degrees(np.arctan2(z,np.hypot(x,y)))


def smooth1(a,sd):
    width = math.ceil(4*sd)
    grid = np.arange(-width,width+1)/sd
    f = np.exp(-.5*grid**2)
    return np.convolve(np.pad(a,width,mode='edge'),f/f.sum(),mode='valid')


def cic(xyz, values, extent):
    """Trilinear cloud-in-cell on a Z,Y,X texture, with no axis wrapping."""
    x = xyz*(N/(2*extent))+(N-1)/2
    j = np.floor(x).astype('i4')
    good = ((j>=0)&(j<N-1)).all(axis=0)
    a = values[good]
    u,v,w = (x-j)[:,good]
    k = j[0,good]+N*(j[1,good]+N*j[2,good])
    out = np.zeros(N**3)
    for dx, fx in enumerate((1-u,u)):
        for dy, fy in enumerate((1-v,v)):
            for dz, fz in enumerate((1-w,w)):
                cell = k+dx+N*(dy+N*dz)
                out += np.bincount(cell,a*fx*fy*fz,minlength=out.size)
    return out.reshape(SHAPE)


def blur(x, n=1):
    for _ in range(n):
        for axis in range(3):
            x = .5*x+.25*(np.roll(x,1,axis)+np.roll(x,-1,axis))
    return x


def calibration(lon):
    return ((lon-140)%360<12)|((lon-178)%360<12)|((lon-307)%360<12)


def hidden(lon,split=1):
    # Three predetermined contiguous 12 degree strips through all depths.
    blind = ((lon-110)%360<12)|((lon-212)%360<12)|((lon-340)%360<12)
    return blind|calibration(lon) if split==2 else blind


def spectrum(k):
    """Smooth Eisenstein-Hu transfer, wavenumber in inverse Mpc."""
    om, ob = OM*H**2,OB*H**2
    f = ob/om
    sound = 44.5*math.log(9.83/om)/math.sqrt(1+10*ob**.75)
    shape = 1-.328*math.log(431*om)*f+.38*math.log(22.3*om)*f*f
    gamma = om*(shape+(1-shape)/(1+(.43*k*sound)**4))
    q = k*(2.72548/2.7)**2/gamma
    L = np.log(2*math.e+1.8*q)
    T = L/(L+(14.2+731/(1+62.5*q))*q*q)
    return k**NS*T*T


def normalize():
    k = np.geomspace(1e-6,500,18000)
    x = k*8/H
    top = 3*(np.sin(x)-x*np.cos(x))/x**3
    return SIG8**2*2*np.pi**2/np.trapezoid(spectrum(k)*k*k*top**2,k)


def amplitude(step):
    f = np.fft.fftfreq(N)*2*np.pi/step
    k = np.sqrt(f[:,None,None]**2+f[None,:,None]**2+f[None,None,:]**2)
    # Smoothed Gaussian modes. Use the same filter in every direction.
    P = normalize()*spectrum(k)*np.exp(-(.82*k*step)**2)/step**3
    scale = math.sqrt(P.mean())
    root = np.sqrt(P[:,:,:N//2+1]).astype('f4')/scale
    return root, scale


class Grid:
    def __init__(self, extent_ly):
        self.extent = extent_ly/MPC
        self.step = self.extent*2/N
        z,y,x = np.indices(SHAPE, dtype='f4')-(N-1)/2
        self.r = np.sqrt(x*x+y*y+z*z)*self.step
        self.lon, self.lat = sky((x,y,z))
        self.gal = np.einsum('ij,j...->i...',GL.astype('f4'),[x,y,z])
        self.glon, self.glat = sky(self.gal)
        self.inside = self.r<self.extent
        self.test = hidden(self.lon)
        self.cal = calibration(self.lon)
        self.alm, self.sigma = amplitude(self.step)


def proxy(grid, observed, expected, scope, min_mean, blur_steps, cap):
    # Blur both intensities before taking their ratio. This corrects the
    # radial and angular selection, including partial cells on the boundary.
    x = blur(observed,blur_steps)
    y = blur(expected,blur_steps)
    active = scope & (y>=min_mean) & (grid.r>.8*grid.step) & (grid.r<.95*grid.extent)
    # Approximate log bias for a sparse, overlapping tracer population.
    # This is not a calibrated galaxy-to-dark-matter conversion.
    raw = np.clip(np.log((x+.4*min_mean)/(y+.4*min_mean)), -3.2,3.2)
    ratio = np.clip((y-min_mean)/(y+min_mean),0,1)
    strength = active*cap*ratio
    return raw, strength


def distant(grid, counts, holdout):
    """Bin real observations and a separable selection function with the
    identical CIC kernel. The training radial profiles, footprint and
    contrast normalization exclude *all* withheld directions."""
    lat = counts.shape[1]
    d,a = np.indices((lat,2*lat))
    lon,dec = (a+.5)*180/lat,(d+.5)*180/lat-90
    ray = rays(lon,dec)
    omit = hidden(lon,holdout) if holdout else np.zeros(lon.shape,bool)
    cur = np.zeros((2,2,*SHAPE))
    for group,rows in enumerate([counts[:64],counts[64:112]]):
        scale = (2.5e8 if group==0 else 32e9/48)/MPC
        # The sky profile for evaluating a held strip only defines its
        # target variable. It is never available to the estimator.
        total = rows.sum(axis=0)
        lines = total>=np.maximum(8,24*np.cos(np.radians(dec)))
        fit = lines&~omit
        radial = rows[:,fit].sum(axis=1)/total[fit].sum()
        for i,probability in enumerate(radial):
            r = (i+.5)*scale
            if r>grid.extent*1.1 or probability==0:
                continue
            for side,mask in enumerate([fit,lines&omit&(~hidden(lon) if holdout==2 else True)]):
                if not mask.any():
                    continue
                pos = r*ray[:,mask]
                cur[side,0] += cic(pos,rows[i][mask],grid.extent)
                cur[side,1] += cic(pos,total[mask]*probability,grid.extent)
    exc = hidden(grid.lon,holdout)
    return [proxy(grid,u,v,grid.inside if not holdout else
                  (~exc if k==0 else (grid.cal if holdout==2 else grid.test)),
                  1.5 if grid.extent<3000 else 4.,1,3.2) for k,(u,v) in enumerate(cur)]


def local(grid, points, holdout, cf=False):
    """Nearby surveys in redshift (2MRS) or distance modulus space (CF4).
    Never discard a distance without accounting for the same sky window."""
    rad = np.sqrt((points**2).sum(axis=0))
    lon,dec = sky(points)
    def window(l,b):
        return np.abs(b)>np.where((l+30)%360<60,8,5)
    valid = window(*sky(GL@points))
    area_lon = np.arange(.25,360,.5)
    sphere = rays(area_lon[None,:],np.degrees(np.arcsin(np.linspace(-.999,.999,480)[:,None])))
    vis = window(*sky(np.einsum('ij,j...->i...',GL,sphere)))
    masked = hidden(lon,holdout) if holdout else np.zeros_like(valid)
    accessible = vis & ~hidden(area_lon,holdout)[None,:] if holdout else vis
    train = valid&~masked
    interval = 1. if grid.extent<50 else 2.
    edges = np.arange(0,grid.extent*1.6+45,interval)
    n = np.histogram(rad[train],bins=edges)[0].astype(float)
    vol = np.diff(edges**3)*(4*np.pi/3)*accessible.mean()
    # Reflect both the counts and the shell volume at the origin.
    def smooth(w):
        return smooth1(np.r_[w[::-1],w],(5 if grid.extent<50 else 11)/interval)[w.size:]
    rate = smooth(n)/smooth(vol)
    expected = grid.step**3*np.interp(grid.r,edges[1:]-interval*.5,rate)
    out = []
    exposed = window(grid.glon,grid.glat)
    exc = hidden(grid.lon,holdout)
    for k,index in enumerate([train,valid&masked&(~hidden(lon) if holdout==2 else True)]):
        scope = exposed&(grid.inside if not k else False) if not holdout else exposed&(
            ~exc if k==0 else (grid.cal if holdout==2 else grid.test))
        obs = cic(points[:,index],np.ones(index.sum()),grid.extent)
        small = grid.extent<50
        out.append(proxy(grid,obs,expected*scope,scope,.002 if small else .045,
                         6 if small else 2,1.3 if cf else 2.8))
    return out


def tracers(grid,ledger,holdout):
    counts,near,cf = ledger
    if grid.extent>1000:
        primary = distant(grid,counts,holdout)
    else:
        primary = local(grid,near,holdout)
    def normalize(fields):
        (y,w),(v,t) = fields
        assert (w>0).sum()>10
        mu = (w*y).sum()/w.sum()
        sigma = math.sqrt((w*(y-mu)**2).sum()/w.sum())
        return (y-mu)/sigma, w, (v-mu)/sigma,t
    y,w,v,t = normalize(primary)
    if grid.extent<1000:
        # Distances partly overlap the flux-limited 2MRS population.
        # Blend standardized contrasts. Do not count them as independent.
        q,p,_,_ = normalize(local(grid,cf,holdout,True))
        y = (y*w+q*p)/np.maximum(w+p,1e-8)
        w = np.maximum(w,p)
    assert np.isfinite(y).all()
    if holdout:
        assert not np.any(w[hidden(grid.lon,holdout)]) and not np.any(t[~(grid.cal if holdout==2 else grid.test)])
    return tuple(np.asarray(z,dtype='f4') for z in (y,w,v,t))


class Projection:
    """A low-resolution weak lensing constraint, with no redshift assigned
    to individual sky pixels. Kappa is integrated once along each ray.
    Assume independent, large residuals for unresolved modes/noise."""
    def __init__(self, grid, holdout):
        self.bin = np.zeros(0, dtype=int)
        self.index = np.zeros(0, dtype=int)
        self.coeff = np.zeros(0, dtype='f4')
        self.value = np.zeros(0, dtype='f4')
        if grid.extent<1000:
            return
        k = np.frombuffer(module_data("Lensing","kappa"),dtype='<i2').reshape(256,512)*1e-5
        w = np.frombuffer(module_data("Lensing","mask"),dtype='u1').reshape(256,512)/255
        lat,lon = np.indices(k.shape)
        lat = (lat+.5)*180/256-90
        lon = (lon+.5)*360/512
        if holdout:
            eq = np.einsum('ij,j...->i...',GL.T,rays(lon,lat))
            w[hidden(sky(eq)[0],holdout)] = 0
        # Roughly equal-area bins. Treat the observed sky as noisy on
        # scales below the Cartesian field resolution, especially at low z.
        height, width = 32, 80
        size = height*width
        def pixel(l,b):
            return ((l%360*width/360).astype(int)%width+width*
                    np.clip(((1+np.sin(np.radians(b)))*height/2).astype(int),0,height-1))
        nodes = pixel(lon,lat).ravel()
        def stack(v):
            return np.bincount(nodes,(v*np.cos(np.radians(lat))).ravel(),minlength=size)
        weight = stack(w)
        valid = weight/stack(1)>.72
        val = stack(k*w)/np.maximum(weight,1e-6)
        loc = pixel(grid.glon,grid.glat)
        select = grid.inside & (grid.r<CHI[-1]) & (grid.r>grid.step*3) & valid[loc]
        if holdout:
            select &= ~hidden(grid.lon,holdout)
        self.index = np.flatnonzero(select)
        self.bin = loc[select]
        r = grid.r[select]
        scale = np.interp(r,CHI,A[::-1])
        a = np.r_[0.,A]
        matter = OM/(OM+(1-OM)*a**3)
        # Growth from f=dlogD/dloga ~ Omega_m^0.55.
        dlog = .5*(matter[2:]**.55+matter[1:-1]**.55)*np.diff(np.log(A))
        D = np.interp(scale,A,np.exp(-np.r_[np.cumsum(dlog[::-1])[::-1],0.]))
        noise = max(.008, float(val[valid].std()))
        factor = 1.5*OM*(H*100/C)**2*grid.sigma*grid.step**3/(4*np.pi/size)
        self.coeff = np.asarray(factor*(1-r/CHI[-1])*D/(r*scale*noise),dtype='f4')
        self.value = np.asarray(np.where(valid,val/noise,0),dtype='f4')

    def apply(self,x):
        return np.bincount(self.bin,self.coeff*x.ravel()[self.index],minlength=len(self.value)).astype('f4')

    def transpose(self,z):
        y = np.zeros(N**3,dtype='f4')
        y[self.index] = self.coeff*z[self.bin]
        return y.reshape(SHAPE)


def solve(grid,y,w,lens,seed=None):
    """Solve (I + C^1/2 (W + B^T B) C^1/2) u = b by conjugate gradients.
    Random prior + perturbations to both likelihoods produce conditional
    samples in the linear surrogate. Residual and iteration cap are checked.
    """
    def smooth(x):
        return np.fft.irfftn(np.fft.rfftn(x)*grid.alm)
    def product(x):
        m = smooth(x)
        return x+smooth(w*m+lens.transpose(lens.apply(m)))
    def dot(u,v):
        return (u*v).sum(dtype=np.float64)
    rhs = w*y
    z = lens.value
    if seed is not None:
        rng = np.random.default_rng(seed)
        rhs = rhs+np.sqrt(w)*rng.standard_normal(SHAPE,dtype='f4')
        z = z+rng.standard_normal(len(z),dtype='f4')
    r = smooth(rhs+lens.transpose(z))
    if seed is not None:
        r += rng.standard_normal(SHAPE,dtype='f4')
    a = np.zeros_like(y)
    p = r.copy()
    rr = initial = dot(r,r)
    for it in range(220):
        q = product(p)
        alpha = rr/dot(q,p)
        a += np.float32(alpha)*p
        r -= np.float32(alpha)*q
        res = dot(r,r)
        if res < initial*1e-6:
            break
        p = r+np.float32(res/rr)*p
        rr = res
    residual = math.sqrt(res/initial)
    if not residual<.001:
        raise ArithmeticError(f'CG residual {residual} on {grid.extent:.1f} Mpc')
    return smooth(a), it+1, residual


def calibrate(grid,ledger):
    """Fit a convex shrinkage estimator on independent, contiguous
    calibration wedges. The separate test wedges are not available here."""
    y,w,v,t = tracers(grid,ledger,2)
    raw,_,_ = solve(grid,y,w,Projection(grid,2))
    local_fit = blur(y*w,4)/np.maximum(blur(w,4),.01)
    take = (t>.15)&grid.inside&~grid.test&grid.cal
    assert (w[grid.test|grid.cal]==0).all() and take.sum()>150
    # Two features and a shrinkage to the training mean. The constrained
    # least-squares search includes each of the three single predictors.
    X = np.array([raw[take],local_fit[take]],dtype=float)
    u = v[take].astype(float)
    K = X@X.T
    r = X@u
    best = min(((float(b@K@b-2*b@r),tuple(float(x) for x in b))
                for i in range(101) for j in range(101-i)
                for b in (np.array([.01*i,.01*j]),)),key=lambda x:x[0])[1]
    model = dict(samples=int(take.sum()),filter=round(best[0],2),neighbour=round(best[1],2))
    print('blind calibration',int(grid.extent),model,flush=True)
    return model


def learned(model,raw,neighbour):
    return model['filter']*raw+model['neighbour']*neighbour


def validate(grid,ledger,model):
    y,w,v,t = tracers(grid,ledger,True)
    obs = Projection(grid,True)
    estimate, count, residual = solve(grid,y,w,obs)
    # Test the observed log-density contrast, not the conditional draws,
    # and keep the null and a cheap local interpolant for comparison.
    test = (t>.15)&grid.inside
    neighbour = blur(y*w,4)/np.maximum(blur(w,4),.01)
    def score(p):
        a,b = p[test].astype(float),v[test].astype(float)
        return [round(float(z),5) for z in (np.mean(np.abs(a-b)),np.mean((a-b)**2)**.5,
                np.corrcoef(a,b)[0,1] if a.std()>0 else 0.)]
    values = dict(n=int(test.sum()),mean=score(np.zeros_like(v)),local=score(neighbour),
                  filter=score(estimate),model=score(learned(model,estimate,neighbour)),steps=count,residual=round(residual,7))
    print('strip validation',int(grid.extent),'Mpc',values,flush=True)
    return values


def compile_level(extent,ledger):
    grid = Grid(extent)
    start = time.monotonic()
    model = calibrate(grid,ledger)
    test = validate(grid,ledger,model)
    y,w,_,_ = tracers(grid,ledger,False)
    lens = Projection(grid,False)
    mean,iterations,residual = solve(grid,y,w,lens)
    # The per-cell ensemble deviation is a diagnostic of model spread,
    # not a frequentist confidence interval. The support indicator uses
    # the support of the smoothed proxy (no random points).
    moment = np.zeros_like(mean)
    base = learned(model,mean,blur(y*w,4)/np.maximum(blur(w,4),.01))
    active = grid.inside
    for i in range(12):
        x,it,err = solve(grid,y,w,lens,seed=1543861+73*i+EXTENTS.index(extent))
        iterations = max(iterations,it)
        residual = max(residual,err)
        moment += (x-mean)**2
        if i==0:
            # Keep one conditioned physical history. The other draws
            # estimate its uncertainty and are never alternate timelines.
            flow = base+(x-mean)
    spread = np.sqrt(moment/12)
    strength = np.minimum(1,w/3.2)
    result = np.stack([np.clip(np.round(128+23*x[active]),0,255) for x in [flow,base]]+
         [np.round(255*strength[active]),np.minimum(255,np.round(spread[active]*127))],axis=1)
    assert np.isfinite(result).all() and (result[:,0]!=result[:,1]).mean()>.85
    out = dict(extent=extent, width=N, cell=grid.step, sigma=grid.sigma,
               covered=round(float((strength[active]>0).mean()),6), test=test,
               fit=model, cgSteps=iterations, residual=round(residual,7), trials=12,
               data=base64.b64encode(result.astype('u1').tobytes()).decode('ascii'))
    print('full', 'Mpc',int(grid.extent),'residual',out['residual'],'steps',iterations,
          'support',out['covered'],'time',round(time.monotonic()-start,1),flush=True)
    return out


if __name__ == "__main__":
    ledger = read_ledger()
    fields = [compile_level(r,ledger) for r in EXTENTS]
    dest = ENGINE/'RelationCloudWebData.js'
    note = '// Generated by tools/world/build_web.py, see SURVEY-CREDITS.md.\n'
    text = json.dumps(fields, allow_nan=False, separators=(',',':'))
    dest.write_text(note+'export const webLevels='+text+';\n',encoding='utf-8',newline='\n')
    print('WebData',dest.stat().st_size,'bytes')
