"""Independent checks on the external dataset (training runs only)."""
import numpy as np, pandas as pd, warnings
from pathlib import Path
from scipy.spatial import cKDTree
from sklearn.gaussian_process import GaussianProcessRegressor as R
from sklearn.gaussian_process.kernels import Matern, WhiteKernel, ConstantKernel as Ck
from m6sur.data import Dataset, face_geometry, node_geometry
from m6sur import metrics as M
warnings.filterwarnings("ignore")
ds=Dataset("~/m6/data/ext_immordino"); w=ds.weights/ds.weights.sum()
k=lambda: Ck(1,(1e-3,1e5))*Matern([1,1],(.05,30),nu=2.5)+WhiteKernel(1e-3,(1e-9,1e2))
def gpr(U,y,Q):
    m,s=y.mean(),y.std(); return R(k(),alpha=0,n_restarts_optimizer=3,random_state=0).fit(U,(y-m)/s).predict(Q)*s+m
tot=0
L=pd.read_csv(Path("~/m6/data/ext_immordino/loads.csv").expanduser()).set_index("case_id").loc[ds.case_ids,["CL","CD","CMy"]].to_numpy()
el,ep=[],[]
for f,fit,val in ds.cv():
    lo,sp=ds.X[fit].min(0),np.ptp(ds.X[fit],axis=0); U,Q=(ds.X[fit]-lo)/sp,(ds.X[val]-lo)/sp
    for j in range(1):
        el+=list(gpr(U,L[fit,j],Q)-L[val,j])
    P=lambda u: np.stack([u[:,0]**a*u[:,1]**b for a in range(5) for b in range(5-a)],1)
    ep+=list(P(Q)@np.linalg.lstsq(P(U),L[fit,0],rcond=None)[0]-L[val,0])
    if f in (3,6):
        Y=np.asarray(ds.Y[fit],float); mu=Y.mean(0); u,s,vt=np.linalg.svd((Y-mu)*np.sqrt(w),full_matrices=False)
        K={3:12,6:10}[f]
        a=np.stack([gpr(U,u[:,i]*s[i],Q) for i in range(K)],1)
        p=mu+a@vt[:K]/np.sqrt(np.maximum(w,1e-300))
        print("fold",f,"sklearn SVD+GPR rmse",np.sqrt((((p-ds.Y[val])**2)@w).mean()))
print("CL cv mae: sklearn GPR",np.abs(el).mean()," quartic polynomial",np.abs(ep).mean())
# effect of the project sweep grid on shock detection: training fields moved to the faces of each project grid
class D: pass
for g in ("g2","g3"):
    p=[q for q in (Path.home()/f"m6/repo/data/grids/{g}/surface.npz",Path.home()/f"m6/data/grids/{g}/surface.npz") if q.exists()]
    if not p: print(g,"no surface.npz"); continue
    z=np.load(p[0]); pk=[x for x in z.files]; F=z["faces"]; P=z["points"]
    d=D(); c,n,a=face_geometry(P,F); d.mesh={"points":P,"faces":F}; d.location="face"; d.weights=a
    if (n[c[:,2]>0.02,2].mean()<0): n=-n
    st=M.Stations(d); s0=M.Stations(ds); t=cKDTree(np.c_[ds.coords,0.05*ds.normals]); dist,ix=t.query(np.c_[c,0.05*n],k=1)
    rows=[M.compare_shocks(r,q) for i in ds.train_index for r,q in zip(s0.shocks(ds.Y[i],ds.X[i,0]),st.shocks(np.asarray(ds.Y[i])[ix],ds.X[i,0]))]
    print(g,pk,len(F),"faces, upper section points",[len(x) for x in st.x_c],{k:round(v,3) for k,v in M.shock_summary(rows).items()})
