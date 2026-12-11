"""Independent fixed-geometry sensitivity analysis, not a PcatMeasure rerun.
Usage: python radius_sensitivity.py /path/to/P01_H02_folder --out radius_sensitivity.csv
Requires numpy and nibabel. Input NIfTI files must share a grid.
"""
import argparse,csv
from pathlib import Path
import numpy as np

def evaluate(ct, masks, affine):
    if not np.allclose(affine[:3,:3],np.diag(np.diag(affine[:3,:3]))): raise ValueError('Expected axis-aligned RAS grid')
    x,y,z=[affine[i,3]+np.arange(ct.shape[i])*affine[i,i] for i in range(3)]
    d2=x[:,None,None]**2+y[None,:,None]**2
    axial=(z[None,None,:]>=-20-1e-5)&(z[None,None,:]<20-1e-5)
    valid=(ct>=-190)&(ct<=-30); voxel=abs(np.linalg.det(affine[:3,:3])); rows=[]
    for b,r in [('lumen',1.5),('outer_wall',2.)]:
        group=[]
        for pct in [-20,-10,-5,0,5,10,20]:
            R=3*r*(1+pct/100); roi=(d2<=R**2+1e-5)&axial&~masks[b]; fat=roi&valid
            group.append(dict(boundary=b,perturbation_pct=pct,radius_mm=r*(1+pct/100),radius_factor=3*(1+pct/100),roi_radius_mm=R,pcat_hu=float(ct[fat].mean(dtype=np.float64)),fat_voxels=int(fat.sum()),fat_volume_mm3=float(fat.sum()*voxel),roi_volume_mm3=float(roi.sum()*voxel)))
        baseline=group[3]
        for row in group:
            row['delta_hu']=row['pcat_hu']-baseline['pcat_hu']; row['delta_volume_pct']=100*(row['fat_volume_mm3']/baseline['fat_volume_mm3']-1)
        rows.extend(group)
    return rows

def main():
    import nibabel as nib
    p=argparse.ArgumentParser(); p.add_argument('folder',type=Path);p.add_argument('--out',type=Path,default=Path('radius_sensitivity.csv'));a=p.parse_args()
    im=nib.load(a.folder/'ct.nii.gz'); ct=im.get_fdata(dtype=np.float32); masks={}
    for b in ['lumen','outer_wall']:
        m=nib.load(a.folder/(b+'.nii.gz')); assert m.shape==im.shape and np.allclose(m.affine,im.affine);masks[b]=np.asarray(m.dataobj)>0
    rows=evaluate(ct,masks,im.affine)
    with a.out.open('w',newline='') as f: w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
if __name__=='__main__':main()
