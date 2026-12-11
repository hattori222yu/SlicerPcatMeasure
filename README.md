# PcatMeasure Extension for 3D Slicer
Peri-Coronary Adipose Tissue (PCAT) Measurement Tool

## Overview

This extension provides PCAT (Peri-Coronary Adipose Tissue) attenuation measurement
based on coronary centerlines.

## Included Modules
* PcatMeasure
* CoronaryCenterlineCrossSection

## Requirements

* 3D Slicer 5.8.0 (research evaluation environment; other versions are not guaranteed)
* SlicerVMTK extension (install separately through Extensions Manager if needed)
* No separate Python installation is required for
  the 3D Slicer extension.
* Tested on Windows. Linux and macOS compatibility
  has not been verified.

## Installation

### From GitHub (Development version)

1. Clone this repository:
   ```bash
   git clone https://github.com/hattori222yu/PcatMeasureExtension.git
2.Launch 3D Slicer.

3.Open Edit → Application Settings → Modules.

4.Add the following paths:

5.PcatMeasureExtension/PcatMeasure

6.PcatMeasureExtension/CoronaryCenterlineCrossSection

7.Restart 3D Slicer.

## Usage

### CoronaryCenterlineCrossSection

If you do not have a coronary artery segmentation, you can use this module to create a vessel segmentation for the analysis region of interest.

1. In step [1], select a coronary CT angiography image.

2. Manually create a simple centerline of the coronary artery branch to be analyzed using the Markups > Curve.Note that the start point of the analysis range will be the start point of this curve.Once created, select [2].

3. If necessary, adjust the following parameters before proceeding:
   - **Step along centerline**:  
     The interpolation interval between cross-sections along the centerline.
     A cross-sectional segmentation is generated at each centerline point.
   - **Circle resample points**:  
     The number of points used to generate a closed circular contour
     representing the vessel cross-section (default is 64 points).
   - **Smoothing kernel size**:  
     Controls the strength of morphological smoothing applied to the segmentation. Larger values produce smoother boundaries but may remove fine details.
   - **Lumen kernel size**:  
     Coefficient of how large a circle to make from the initial simple threshold-based coronary artery segmentation (default is 1.5).
   - **threshold**:  
     This is a simple initial segmentation of the coronary arteries. It is a simple thresholding process. Please adjust it if the image is poor.

4. Click **Apply** in step [3] to generate cross-sectional views of the coronary
   artery along the centerline.  
   Adjust each of the control points so that the contour accurately follows
the contrast-enhanced coronary artery lumen.

5. In the Red slice view, scroll using the mouse wheel or move the centerline
   index slider to navigate along the centerline.  
   Review and adjust the contour at every centerline point.
   Each cross-section should be checked at least once.

6. By executing step [4], a corrected coronary artery segmentation is generated
   along the entire centerline based on the edited cross-sections.

7. Click **Go to PCAT Measurement** to proceed to the PCAT analysis module.


### PcatMeasure

This module requires a contrast-enhanced coronary CT image and a segmentation
of the coronary artery to be analyzed. 
 
PCAT attenuation is calculated as the mean CT value of voxels within
the attenuation range of **−190 HU to −30 HU** in a tubular sampling
region with an outer radius of three times the local lumen radius,
excluding the coronary lumen mask.

For easier analysis, it is recommended that the coronary artery segmentation
is separated into left and right coronary arteries.

If you have coronary artery segmentation obtained by deep learning, etc., you can measure PCAT using only this module. In that case, please use the "Manual starting point" button in the options to set the origin of the coronary artery on the coronary CT image or the starting point of the analysis.


1. **Load data from**  
   Select the data source using the checkbox.  
   By default, data are loaded from the current Scene.  
   If unchecked, a file dialog will open to load data from disk.

2. **Segment data**  
   Please select whether the segmentation data you are analyzing has branches.  
   If it comes from the CoronaryCenterlineCrossSection module, Single is OK.  
   If you have branched segmentation, please select Branched.

3. **Target coronary artery**  
   Select the coronary branch to be analyzed.

4. **Select CT Volume** and **Select Segmentation**  
   Select the CT volume and the coronary artery segmentation.  
   If this module is opened using the **Go to PCAT** button from  
   *CoronaryCenterlineCrossSection*, these fields are automatically populated.

5. Click **[1] Get CT Node**.

6. If necessary, use the slider to define the **PCAT range**.  
   Default ranges are:
   - **RCA**: 10.0–50.0 mm  
   - **LAD / LCX**: 0.0–40.0 mm

7. Click **[2] Select branches** to extract a high-precision coronary centerline.  
   The checked branch will be used for analysis.  
   If multiple branches are present, select the branch ID corresponding to  
   the target vessel and confirm that the extracted centerline length is  
   sufficient for analysis.

8. Click **[3] Analysis PCAT** to generate the PCAT region segmentation  
   and perform PCAT analysis.  
   The PCAT values are displayed in the Python Interactor and saved as a `.csv`  
   file in the output directory.

#### CSV Output

The CSV output includes:

- Mean PCAT attenuation (HU).
- PCAT volume (mm³), calculated from voxels within the
  sampling region satisfying the attenuation threshold
  of −190 to −30 HU.
- Tube voltage (kVp), when DICOM metadata are available.
- Unavailable acquisition parameters are recorded as N/A.
- Case identifier and target coronary artery.
- Fiducial coordinates and selected branch IDs.
- HU threshold range (HU_Min and HU_Max).
- Radius factor used for ROI construction.
- Measurement start and end positions (mm).
- Voxel spacing (mm).
- Available CT acquisition parameters.
- 3D Slicer and PcatMeasure versions.
- Measurement status.

#### Options

- **Show PCAT inflammation**  
  Generates a color-mapped visualization of PCAT attenuation; this is not a validated inflammation diagnosis.

- **Manual starting point**  
  On the coronary CT image, set the origin of the coronary artery or the starting point to be analyzed.

- **Reset slicer views**  
  Restores reformatted slice views to their original state.

- **Clear All**  
  Removes all data from the Scene.

- **Clear (except CT)**  
  Removes all data except the CT volume from the Scene.  
  This is useful when analyzing RCA first and then proceeding to LAD or LCX.

- **Back to Coronary Centerline Cross Section**  
  Returns to the *CoronaryCenterlineCrossSection* module to start a new analysis.



## Screenshots
![Coronary Centerline GUI](CoronaryCenterlineCrossSection_GUI.png)
![Coronary segmentation](CoronaryCenterlineCrossSection_seg.png)

![PcatMeasure GUI](PcatMeasure_GUI.png)
![PCAT measurement](PcatMeasure_colormap.png)

## Known Limitations

- This module is intended for research use only.
- If you do not have a coronary artery segmentation, you must manually create the centerline and then create the segmentation.
- PCAT analysis assumes contrast-enhanced coronary CT.
- Results may vary depending on image quality and segmentation accuracy.
- PCAT attenuation is influenced by tube voltage.
  Measurements acquired at different tube voltages should
  not be pooled without appropriate correction or stratification.
- The software does not automatically perform tube-voltage
  correction.

## Disclaimer

This software is intended for research purposes only and is not approved for
clinical use.

## Authors

- Masayuki Hattori, Yamagata University Hospital, Japan
- Daisuke Kinoshita, Yamagata University Hospital, Japan


## Citation

If you use this extension in academic work, we would appreciate citation of the following manuscript, which is currently under review:

Hattori M, et al.
SlicerPcatMeasure: A 3D Slicer Extension for Pericoronary Adipose Tissue Quantification.
Manuscript under review.

Also please cite the 3D Slicer platform and the Vascular Modeling Toolkit (VMTK).

## Acknowledgements



This extension incorporates and modifies portions of the

`ExtractCenterline` module from the 3D Slicer Vascular Modeling Toolkit (VMTK).



Original authors:

\- Andras Lasso (PerkLab)

\- Daniel Haehn (Boston Children's Hospital)

\- Luca Antiga (Orobix)

\- Steve Pieper (Isomics)



The original implementation is part of the 3D Slicer project and is

distributed under the 3D Slicer License.

## License

## License

The original code in SlicerPcatMeasure is distributed under
the 3D Slicer Contribution and Software License Agreement.

Third-party code is subject to its applicable upstream
license terms, including code adapted from SlicerVMTK.

See [LICENSE.txt](LICENSE.txt) and
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
for details.

The applicable license texts are provided in the
[licenses](licenses/) directory.

## Installation through Extensions Manager

The extension index entry was merged in [PR #2307](https://github.com/Slicer/ExtensionsIndex/pull/2307). Availability depends on the Slicer version, platform and successful extension builds. Search for PcatMeasureExtension in Extensions Manager; use the development installation above if unavailable.

## Output and research reproducibility

Outputs are written to `~/SlicerPcatMeasure/output` by default. Case folders are derived from CT names; repeated analyses may overwrite intermediate files. Preserve separate copies for independent runs. Files 03–08 contain merged centerlines, selected centerline, tube surface, vessel intersection, geometric ROI and HU-filtered fat mask, respectively. CSV metadata availability depends on the input.

The research sensitivity button is intended only for the straight single-branch Z-axis phantom, using RCA 10–50 mm. It varies radius, transverse centerline position or interval origin one at a time. See [reproducibility notes](docs/research_reproducibility.md). The lumen-based definition is not interchangeable with an independently delineated outer-wall definition. Clinical accuracy and interobserver reproducibility have not been established.

Clear All removes the entire Slicer scene; save unrelated work first. Verify the selected vessel, branch path and available length before interpreting results.
