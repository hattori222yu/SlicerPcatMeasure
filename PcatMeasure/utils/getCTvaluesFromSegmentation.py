# -*- coding: utf-8 -*-
"""
Created on Fri Dec 12 11:27:14 2025

@author: Hattori
"""
import slicer.util
import slicer
import csv
import numpy as np
import os
def appendMeanToCSV(csvPath, filename, arteryname, meanValue, i, j, k,
                    measurement_parameters=None, volumeNode=None):
    params = measurement_parameters or {}
    row = {
        "filename": filename, "artery": arteryname,
        "mean_CT_value": "N/A" if meanValue is None else f"{meanValue:.3f}", "I": i, "J": j, "K": k,
        "SlicerVersion": str(slicer.app.applicationVersion),
        "ExtensionVersion": params.get("ExtensionVersion", "unknown"),
        "PCAT_Start_mm": params.get("PCAT_Start_mm", "N/A"),
        "PCAT_End_mm": params.get("PCAT_End_mm", "N/A"),
        "RadiusFactor": params.get("RadiusFactor", "N/A"),
        "SelectedBranchIDs": params.get("SelectedBranchIDs", "N/A"),
        "HU_Min": -190, "HU_Max": -30,
        **{key: params.get(key, "N/A") for key in (
            "PCAT_Volume_mm3", "PCAT_VoxelCount", "ROI_Volume_mm3",
            "SelectedLength_mm", "MeasurementStatus", "ErrorMessage")},
    }
    if volumeNode is not None:
        spacing = volumeNode.GetSpacing()
        row.update(zip(("Spacing_X_mm", "Spacing_Y_mm", "Spacing_Z_mm"), spacing))
    else:
        row.update(dict.fromkeys(("Spacing_X_mm", "Spacing_Y_mm", "Spacing_Z_mm"), "N/A"))

    # Do not infer acquisition parameters from image spacing or file names.
    tags = {"Manufacturer": "0008,0070", "ManufacturerModelName": "0008,1090",
            "KVP": "0018,0060", "XRayTubeCurrent": "0018,1151",
            "Exposure": "0018,1152", "SliceThickness": "0018,0050",
            "ConvolutionKernel": "0018,1210",
            "ReconstructionAlgorithm": "0018,9315",
            "AcquisitionTime": "0008,0032",
            "ContrastBolusAgent": "0018,0010",
            "ContrastBolusStartTime": "0018,1042"}
    uid_text = volumeNode.GetAttribute("DICOM.instanceUIDs") if volumeNode is not None else None
    for key, tag in tags.items():
        value = "N/A"
        if uid_text:
            try:
                db = slicer.dicomDatabase
                if db is not None:
                    values = [db.instanceValue(uid, tag) for uid in uid_text.split()]
                    if values and all(v and v == values[0] for v in values):
                        value = values[0]
            except Exception:
                pass
        row[key] = value

    os.makedirs(os.path.dirname(os.path.abspath(csvPath)), exist_ok=True)
    fields = list(row)
    has_header = os.path.isfile(csvPath) and os.path.getsize(csvPath) > 0
    if has_header:
        with open(csvPath, newline="", encoding="utf-8-sig") as f:
            if next(csv.reader(f), None) != fields:
                raise ValueError("CSV header mismatch; preserve the existing file and choose a new output file: " + csvPath)
    with open(csvPath, "a", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fields)
        if not has_header:
            writer.writeheader()
        writer.writerow(row)


def getCTvaluesFromSegmentation(segNode, volumeNode, filename, arteryname,
                                save_dir, branch_start_corrdinate,
                                measurement_parameters=None, *, export_csv=True):
    # --- 1. to LabelMap ---
    #referenceGeometry = slicer.modules.segmentations.logic().GetVolumeNodeGeometry(self.ctNode)

    labelNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
    slicer.modules.segmentations.logic().ExportAllSegmentsToLabelmapNode(
        segNode, labelNode,  slicer.vtkSegmentation.EXTENT_REFERENCE_GEOMETRY
    )

    # --- 2. LabelMap → NumPy array ---
    labelArray = slicer.util.arrayFromVolume(labelNode)
    #print("labelArray.shape",labelArray.shape)
    # --- 3. CT Volume → NumPy array ---
    ctArray = slicer.util.arrayFromVolume(volumeNode)
    #print("ctArray.shape",ctArray.shape)
    # --- 4. extract label==1 ---
    mask = labelArray > 0
    ct_values = ctArray[mask]

    # --- 5. labelNode delete ---
    slicer.mrmlScene.RemoveNode(labelNode)
    
    
    hu_min = -190
    hu_max = -30
    
    
    masked_values = ct_values[(ct_values >= hu_min) & (ct_values <= hu_max)]
    
    if masked_values.size == 0:
        mean_hu = None   
    else:
        mean_hu = masked_values.mean()
    
    if mean_hu is None:
        slicer.util.warningDisplay("Segmentation is empty.")
    if export_csv:
        params = dict(measurement_parameters or {})
        voxel_volume = float(np.prod(volumeNode.GetSpacing()))
        params.update(PCAT_Volume_mm3=float(masked_values.size * voxel_volume),
                      PCAT_VoxelCount=int(masked_values.size),
                      ROI_Volume_mm3=float(ct_values.size * voxel_volume),
                      MeasurementStatus="OK" if mean_hu is not None else "EMPTY_FAT_MASK",
                      ErrorMessage="" if mean_hu is not None else "No voxels within HU thresholds")
        appendMeanToCSV(os.path.join(save_dir, "PCAT_mean_CT.csv"),
                        filename, arteryname, mean_hu, *branch_start_corrdinate,
                        measurement_parameters=params, volumeNode=volumeNode)
    return ct_values, masked_values, mean_hu
