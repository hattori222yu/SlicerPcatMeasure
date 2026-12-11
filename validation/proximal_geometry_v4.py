import argparse, re, gzip, struct, tempfile, zipfile
from pathlib import Path
import numpy as np
import pandas as pd
import vtk
from vtk.util.numpy_support import vtk_to_numpy
from scipy.spatial import cKDTree
ROOT=Path.cwd()
PCAT=ROOT/'100_不足分'/'PCAT_segment_test_maenoyatu_to_tuika'/'output'
MASK=ROOT/'3_Test_analysys'
MODELS={'GT':'GT','nnunet':'nnunet','umamba':'Umamba'}
STEP=.5

def nii(p):
    b=gzip.open(p,'rb').read(); e='<' if struct.unpack_from('<i',b)[0]==348 else '>'
    if struct.unpack_from(e+'i',b)[0]!=348 or struct.unpack_from(e+'h',b,254)[0]<=0: raise ValueError('NIfTI-1 sform required')
    sh=struct.unpack_from(e+'8h',b,40)[1:4]; dt={2:'u1',4:'i2',8:'i4',16:'f4',64:'f8',256:'i1',512:'u2',768:'u4'}[struct.unpack_from(e+'h',b,70)[0]]
    a=np.frombuffer(b,dtype=e+dt,offset=int(struct.unpack_from(e+'f',b,108)[0]),count=np.prod(sh)).reshape(sh[::-1]); A=np.eye(4); A[:3]=np.array(struct.unpack_from(e+'12f',b,280)).reshape(3,4)
    sl,it=struct.unpack_from(e+'2f',b,112)
    if sl and np.isfinite(sl) and (sl!=1 or it!=0): a=a*sl+it
    # Accept a single foreground label of 1 or 2, never merge mixed labels.
    if not (np.all((a==0)|(a==1)) or np.all((a==0)|(a==2))):
        raise ValueError(f'unsupported or mixed mask labels {np.unique(a)}: {p}')
    return a>0,A

def poly(p):
    r=vtk.vtkPolyDataReader(); r.SetFileName(str(p)); r.ReadAllScalarsOn(); r.ReadAllFieldsOn(); r.Update(); d=r.GetOutput(); return d

def one(folder,pattern):
    p=list(folder.glob(pattern))
    if len(p)!=1: raise ValueError(f'{pattern}: {len(p)} files')
    return p[0]

def curve(folder, artery):
    p3=one(folder,f'03_mergedCenterlines_{artery}.vtk'); p6=one(folder,f'06_artery_analysis_range_{artery}.nii.gz'); p5=one(folder,f'05_{artery}_PCAT_Coronary_Wall.vtk'); p7=one(folder,f'07_pcat_{artery}.nii.gz'); choices=list(folder.glob(f'04_branch*_{artery}_*.vtk'))
    if not choices: raise ValueError('04 missing')
    if len(choices)>1:
        scores=[max(abs(p.stat().st_mtime-q.stat().st_mtime) for q in (p3,p5,p6,p7)) for p in choices]; order=np.argsort(scores)
        if scores[order[0]]>120 or scores[order[1]]-scores[order[0]]<2: raise ValueError('ambiguous 04 timestamps')
        p4=choices[order[0]]
    else: p4=choices[0]
    d=poly(p3); c=poly(p4); x=vtk_to_numpy(c.GetPoints().GetData()).astype(float); y=vtk_to_numpy(d.GetPoints().GetData()); rad=vtk_to_numpy(d.GetPointData().GetArray('Radius')); dist,idx=cKDTree(y).query(x)
    if max(dist)>.001: raise ValueError('04 not on 03')
    # 04 is expected to be a single ordered polyline; verify connectivity.
    if c.GetNumberOfLines()!=1: raise ValueError('04 not single polyline')
    ids=c.GetCell(c.GetNumberOfVerts()).GetPointIds(); ix=np.array([ids.GetId(i) for i in range(ids.GetNumberOfIds())]); x=x[ix]; r=rad[idx[ix]]
    s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(x,axis=0),axis=1))]; keep=np.r_[True,np.diff(s)>1e-8]; x,r,s=x[keep],r[keep],s[keep]; t=np.linspace(0,s[-1],int(np.ceil(s[-1]/STEP))+1); return np.column_stack([np.interp(t,s,x[:,i]) for i in range(3)]),np.interp(t,s,r),s[-1],p4,p6

def project(x,y,r):
    v=np.diff(y,axis=0); w=x[:,None,:]-y[:-1]; t=np.clip(np.einsum('ijk,jk->ij',w,v)/np.sum(v*v,axis=1),0,1); delta=w-t[:,:,None]*v; d=np.linalg.norm(delta,axis=2); j=d.argmin(axis=1); k=np.arange(len(x)); return d[k,j],r[j]+t[k,j]*(r[j+1]-r[j])

def dice(a,b):
    return 2*np.count_nonzero(a&b)/(a.sum()+b.sum()) if a.sum()+b.sum() else np.nan

def compare(g,m,gm,mm):
    x,r,l,_,p=g; y,q,h,_,z=m
    if np.linalg.norm(x[0]-y[-1])+np.linalg.norm(x[-1]-y[0])<np.linalg.norm(x[0]-y[0])+np.linalg.norm(x[-1]-y[-1]): y,q=y[::-1],q[::-1]
    d,qr=project(x,y,q); e,_=project(y,x,r); err=qr-r; out=dict(gt_length=l,model_length=h,mean_distance=d.mean(),symmetric_distance=(d.mean()+e.mean())/2,hd95=max(np.percentile(d,95),np.percentile(e,95)),start_distance=np.linalg.norm(x[0]-y[0]),end_distance=np.linalg.norm(x[-1]-y[-1]),radius_mae=np.abs(err).mean(),radius_bias=err.mean(),radius_rmse=np.sqrt(np.mean(err**2)),radius_relative_mae_pct=100*np.mean(abs(err)/r))
    for t in (1,2,3):
        k=d<=t; out[f'coverage_gt_{t}mm']=k.mean(); out[f'coverage_model_{t}mm']=(e<=t).mean(); out[f'radius_mae_matched_{t}mm']=np.mean(abs(err[k])) if k.any() else np.nan
    a,A=nii(gm); b,B=nii(mm)
    # Map foreground voxel centres without interpolation, allowing signed axis permutations.
    T=np.linalg.solve(A,B); M=T[:3,:3]; R=np.rint(M)
    if not np.allclose(M,R,atol=1e-5,rtol=0) or not np.all(np.abs(R).sum(axis=0)==1) or not np.all(np.abs(R).sum(axis=1)==1) or not np.allclose(T[:3,3],np.rint(T[:3,3]),atol=.001,rtol=0):
        raise ValueError('original mask grids are not on the same voxel lattice')
    ij=np.argwhere(b)[:,::-1]; v=np.rint(ij@T[:3,:3].T+T[:3,3]).astype(int)
    if np.any(v<0) or np.any(v>=np.array(a.shape[::-1])): raise ValueError('model foreground outside reference grid')
    b=np.zeros(a.shape,dtype=bool); b[tuple(v[:,::-1].T)]=True
    out['mask_grid_alignment']='identity' if np.allclose(T,np.eye(4),atol=1e-5,rtol=0) else 'lossless_voxel_mapping' 
    # Shared reference-centred corridor: nearest sampled reference point, radius + 2 mm margin; flat end planes.
    ijk=np.argwhere(a|b)[:,::-1]; pts=ijk@A[:3,:3].T+A[:3,3]; dd,j=cKDTree(x).query(pts); keep=(dd<=r[j]+2)&((pts-x[0])@(x[1]-x[0])>=0)&((pts-x[-1])@(x[-1]-x[-2])<=0); ix=tuple(ijk[keep,::-1].T); out['corridor_dice']=dice(a[ix],b[ix]); out['whole_dice']=dice(a,b)
    # Saved 06 masks may be cropped: map foreground voxel centres to original common grid.
    def indices(path):
        f,F=nii(path); ij=np.argwhere(f)[:,::-1]; world=ij@F[:3,:3].T+F[:3,3]; inv=np.linalg.inv(A); u=world@inv[:3,:3].T+inv[:3,3]; v=np.rint(u).astype(int)
        if np.max(abs(u-v),initial=0)>.001 or np.any(v<0) or np.any(v>=np.array(a.shape[::-1])): raise ValueError('06 grid not aligned')
        return np.ravel_multi_index(v[:,::-1].T,a.shape)
    i,j=indices(p),indices(z); out['saved_range_dice']=2*len(np.intersect1d(i,j))/(len(i)+len(j)); out['gt_centerline_in_mask_fraction']=a[tuple(np.rint((x-A[:3,3])@np.linalg.inv(A[:3,:3]).T).astype(int)[:,::-1].T)].mean()
    return out

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--pcat',type=Path,required=True); ap.add_argument('--mask',type=Path,required=True); ap.add_argument('--out',type=Path); ap.add_argument('--first',type=int,default=801); ap.add_argument('--last',type=int,default=1000); args=ap.parse_args(); out=args.out or args.pcat/'proximal_geometry_analysis_v4'; out.mkdir(parents=True,exist_ok=True); rows=[]; issues=[]
    for n in range(args.first,args.last+1):
      case=f'case_{n:04d}'
      for side,artery in [('R','RCA'),('L','LAD')]:
        for model in ('nnunet','umamba'):
          try:
            def get(m):
                root=args.pcat/f'{MODELS[m]}_{side}'; folder=root/(case+'_0000_nii_gz');
                if not folder.is_dir():
                    candidates=[p for p in root.glob(case+'_*') if p.is_dir()]
                    if len(candidates)!=1: raise ValueError(f'{root}: {case}: {len(candidates)} directories')
                    folder=candidates[0]
                mp=args.mask/m/side/(case+'.nii.gz'); corrected=mp.with_name(case+'_corrected.nii.gz'); return curve(folder,artery),corrected if corrected.exists() else mp
            g,gm=get('GT'); m,mm=get(model); row=compare(g,m,gm,mm); rows.append(dict(case=case,artery=artery,model=model,gt04=str(g[3]),model04=str(m[3]),**row))
          except Exception as ex: issues.append(dict(case=case,artery=artery,model=model,error=str(ex)))
      print(case,flush=True)
    pd.DataFrame(rows).to_csv(out/'per_case_geometry.csv',index=False); pd.DataFrame(issues).to_csv(out/'issues.csv',index=False)
if __name__=='__main__': main()
