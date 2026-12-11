"""Synthetic PCAT phantoms. Python 3.10+, numpy, scipy. No Slicer dependency.
Coordinates: RAS mm; arrays Z,Y,X; NIfTI-1 single-file little endian.
Reference masks are prescribed geometric targets, not VMTK outputs.
"""
import argparse, csv, gzip, json, struct
from pathlib import Path
import numpy as np
from scipy.spatial import cKDTree


def save_nii(path, a, spacing, origin):
    a = np.ascontiguousarray(a, dtype='<f4' if a.dtype.kind=='f' else 'u1')
    h=bytearray(352)
    struct.pack_into('<i',h,0,348)
    struct.pack_into('<8h',h,40,3,*a.shape[::-1],1,1,1,1)
    struct.pack_into('<2h',h,70,16 if a.dtype.kind=='f' else 2,32 if a.dtype.kind=='f' else 8)
    struct.pack_into('<8f',h,76,1,*spacing,1,1,1,1)
    struct.pack_into('<f',h,108,352); struct.pack_into('<f',h,112,1)
    h[123]=2; struct.pack_into('<h',h,254,1)
    for i in range(3):
        row=[0.,0.,0.,float(origin[i])]; row[i]=spacing[i]
        struct.pack_into('<4f',h,280+16*i,*row)
    h[344:348]=b'n+1\0'
    with gzip.open(path,'wb',compresslevel=3) as f: f.write(h); f.write(a.tobytes())


def make(out, shape, hu, spacing, diameter, wall, seed):
    out.mkdir(parents=True,exist_ok=True)
    # Fixed physical FOV, approximately 40 x 40 x 80 mm, with centered voxel grid.
    n=np.ceil(np.array([40,40,80])/spacing).astype(int)
    origin=-(n-1)*np.array(spacing)/2
    x,y,z=[origin[i]+np.arange(n[i])*spacing[i] for i in range(3)]
    Z,Y,X=np.meshgrid(z,y,x,indexing='ij',sparse=True)
    r=diameter/2
    t=np.linspace(0,60,6001)
    cx=3*np.sin(2*np.pi*t/30) if shape=='P04' else np.zeros_like(t)
    line=np.column_stack((cx,np.zeros_like(t),t-30))
    s=np.r_[0,np.cumsum(np.linalg.norm(np.diff(line,axis=0),axis=1))]
    # Nearest sampled centerline for curved tube, calculated slice-wise.
    if shape=='P04':
        tree=cKDTree(line); d=np.empty(tuple(n[::-1]),np.float32); arc=np.empty_like(d)
        xx,yy=np.meshgrid(x,y)
        for k,zz in enumerate(z):
            q=np.column_stack((xx.ravel(),yy.ravel(),np.full(xx.size,zz)))
            dd,idx=tree.query(q); d[k]=dd.reshape(xx.shape); arc[k]=s[idx].reshape(xx.shape)
        axial=(Z>=-30)&(Z<=30)
    else:
        d=np.sqrt(X*X+Y*Y)+np.zeros_like(Z); arc=Z+30; axial=(arc>=0)&(arc<=60)
    radius=r*(1-0.5*np.exp(-4*np.log(2)*((arc-30)/5)**2)) if shape=='P03' else r
    if shape=='P02':
        # Ellipse axes 4 and 2 mm at default diameter; outer mask adds wall to axes.
        a,b=r*4/3,r*2/3
        lumen=((X/a)**2+(Y/b)**2<=1)&axial
        outer=((X/(a+wall))**2+(Y/(b+wall))**2<=1)&axial
        radius=b
        # Approximate radial distance from ellipse boundary, only for HU field.
        theta=np.arctan2(Y,X); boundary=1/np.sqrt((np.cos(theta)/(a+wall))**2+(np.sin(theta)/(b+wall))**2)
        fatdist=d-boundary
    else:
        lumen=(d<=radius)&axial; outer=(d<=radius+wall)&axial; fatdist=d-radius-wall
    if shape=='P05':
        # Side branch starts at main arc 25 mm, extends 18 mm at 45 degrees.
        u=(X+(Z+5))/np.sqrt(2); v=(X-(Z+5))/np.sqrt(2)
        bd=np.sqrt(v*v+Y*Y); active=(u>=0)&(u<=18)
        lumen=lumen|((bd<=1)&active); outer=outer|((bd<=1+wall)&active)
        fatdist=np.minimum(fatdist,np.where(active,bd-1-wall,np.inf))
    # Background soft tissue outside 12 mm from the outer boundary.
    fat=(fatdist<=12)&(Z>=-35)&(Z<=35)&~outer
    rng=np.random.default_rng(seed)
    if hu=='H01': values=-100.
    elif hu=='H02': values=-60-50*np.clip(fatdist/6,0,1)
    elif hu=='H03': values=np.where((X>0)&(Y>0)&(Z>=-12)&(Z<=-2),-50.,-100.)
    else: values=rng.normal(-100,20,size=tuple(n[::-1])).astype(np.float32)
    ct=np.where(fat,values,40).astype(np.float32); ct[outer]=50; ct[lumen]=350
    for name,arr in [('ct',ct),('lumen',lumen),('outer_wall',outer)]: save_nii(out/(name+'.nii.gz'),arr.astype(np.float32 if name=='ct' else np.uint8),spacing,origin)
    np.savetxt(out/'centerline_ras.csv',np.column_stack((line,s)),delimiter=',',header='x_ras_mm,y_ras_mm,z_ras_mm,arc_mm',comments='')
    results=[]
    # Main-branch target only. For curved/stenotic/elliptic shapes this is a
    # prescribed nearest-centerline target, not an exact VMTK sphere-union oracle.
    for boundary,mask,rr in [('lumen',lumen,radius),('outer_wall',outer,radius+wall)]:
        for start,end,segment in [(10,50,'RCA_like'),(0,40,'LAD_like')]:
            roi=(d<=3*rr)&(arc>=start)&(arc<end)&~mask
            selected=roi&(ct>=-190)&(ct<=-30)
            name=f'{boundary}_{segment}'
            save_nii(out/f'ref_roi_{name}.nii.gz',roi.astype(np.uint8),spacing,origin)
            save_nii(out/f'ref_fat_{name}.nii.gz',selected.astype(np.uint8),spacing,origin)
            results.append(dict(boundary=boundary,segment=segment,roi_voxels=int(roi.sum()),fat_voxels=int(selected.sum()),roi_mm3=float(roi.sum()*np.prod(spacing)),fat_mm3=float(selected.sum()*np.prod(spacing)),pcat_hu=float(ct[selected].mean()) if selected.any() else None,analytic_roi_mm3=float(8*np.pi*rr**2*(end-start)) if shape in ('P01','P06') else None))
    meta=dict(shape=shape,hu=hu,spacing_xyz_mm=spacing,dimensions_xyz=n.tolist(),origin_ras_mm=origin.tolist(),diameter_mm=diameter,wall_mm=wall,seed=seed,main_arc_length_mm=float(s[-1]),ostium_ras_mm=line[0].tolist(),main_endpoint_ras_mm=line[-1].tolist(),branch_origin_ras_mm=[0,0,-5] if shape=='P05' else None,branch_endpoint_ras_mm=[18/np.sqrt(2),0,-5+18/np.sqrt(2)] if shape=='P05' else None,reference_note='Flat arc interval [start,end); nearest-centerline radial target, all input-mask voxels excluded. LAD_like is a geometric interval, not an anatomical LAD bifurcation test. P05 main branch only. Curved tube is sampled; P02 outer ellipse is axis-expanded, not constant normal wall thickness.',results=results)
    (out/'metadata.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
    return [dict(case=out.name,**v) for v in results]


def main():
    p=argparse.ArgumentParser(description=__doc__); p.add_argument('--out',type=Path,default=Path('pcat_phantoms')); p.add_argument('--shape',choices=['all']+[f'P{i:02}' for i in range(1,7)],default='P01'); p.add_argument('--hu',choices=['all','H01','H02','H03','H04'],default='H02'); p.add_argument('--spacing',nargs=3,type=float,default=[.3,.3,.3]); p.add_argument('--diameter',type=float,default=3); p.add_argument('--wall',type=float,default=.5); p.add_argument('--seed',type=int,default=2026); a=p.parse_args()
    if not all(.1<=v<=1 for v in a.spacing) or not 2<=a.diameter<=5 or not .25<=a.wall<=1: p.error('spacing 0.1–1 mm, diameter 2–5 mm, wall 0.25–1 mm')
    rows=[]
    for shape in ([f'P{i:02}' for i in range(1,7)] if a.shape=='all' else [a.shape]):
        for hu in (['H01','H02','H03','H04'] if a.hu=='all' else [a.hu]):
            name=f'{shape}_{hu}_sp'+ 'x'.join(map(str,a.spacing))+f'_d{a.diameter}_w{a.wall}_seed{a.seed}'
            rows.extend(make(a.out/name,shape,hu,a.spacing,a.diameter,a.wall,a.seed)); print(name,flush=True)
    a.out.mkdir(parents=True,exist_ok=True)
    with (a.out/'reference_summary.csv').open('w',newline='',encoding='utf-8') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0])); w.writeheader(); w.writerows(rows)

if __name__=='__main__': main()
