# -*- coding: utf-8 -*-
"""
Created on Wed Jan 14 15:53:15 2026

@author: hattori

This file contains code derived from the ExtractCenterline module
of the 3D Slicer VMTK extension.

Original authors:
Andras Lasso, Daniel Haehn, Luca Antiga, Steve Pieper

Modifications:
- Logic-only extraction
- Integration into PcatMeasure extension

"""


import os
import sys

import re
import pickle
import numpy as np
import logging
#logging.basicConfig(level=logging.INFO)

_thisDir = os.path.dirname(os.path.abspath(__file__))
_utilsDir = os.path.join(_thisDir, "utils")

if _utilsDir not in sys.path:
    sys.path.insert(0, _utilsDir)
import qt
import ctk
import vtk
from vtk.util import numpy_support
from vtk.numpy_interface import dataset_adapter as dsa
import vtk.util.numpy_support

import slicer
from slicer.ScriptedLoadableModule import *

from branch import showMultiCheckPopup
from cal_startpoint import cal_start_point
from save_overlay import exportSegToLabel
from save_overlay import saveOverlayImage
from save_poly import save_poly
from create_curved_cylinder_mask import create_curved_cylinder_mask
from getCTvaluesFromSegmentation import getCTvaluesFromSegmentation, appendMeanToCSV
from extract_centerline_logic import ExtractCenterlineLogic

# Extension version
EXTENSION_VERSION = "1.0.1"

logger = logging.getLogger(__name__)
logger.setLevel(logging.DEBUG)
#
# module information
#
class PcatMeasure(ScriptedLoadableModule):
    def __init__(self, parent):
        ScriptedLoadableModule.__init__(self, parent)
        parent.title = "Pcat measure extension"
        parent.categories = ["Cardiology"]
        parent.contributors = ["hattori (Yamagata university)",
                               "kinoshita (Yamagata university)",
                               "Based on VMTK ExtractCenterline (Lasso et al.)"]
        parent.helpText = """
        Pericoronary adipose tissue (PCAT) measurement module.
        This module computes coronary centerlines and quantifies PCAT attenuation.
        """
        parent.acknowledgementText = """Developed for PCAT project.
        This module uses and modifies code from the Extract Centerline module
        of the 3D Slicer Vascular Modeling Toolkit (VMTK) extension.
        
        Original authors:
        Andras Lasso (PerkLab),
        Daniel Haehn (Boston Children's Hospital),
        Luca Antiga (Orobix),
        Steve Pieper (Isomics).
        
        The original code is distributed under the 3D Slicer license."""

#
# widget_GUI
#
class PcatMeasureWidget(ScriptedLoadableModuleWidget):
    def setup(self):
        ScriptedLoadableModuleWidget.setup(self)
        if not hasattr(self, "logic"):
            self.logic = PcatMeasureLogic()

        self.extractLogic = ExtractCenterlineLogic()
        self.resetWidgetState()
        self.layout = qt.QVBoxLayout()
        
        # title
        titleLabel = qt.QLabel("Pcat measure")
        titleLabel.setStyleSheet("font-weight: bold; font-size: 14px; color: #2a82da;")
        self.layout.addWidget(titleLabel)

        # file path information
        self.ctPathLabel = qt.QLabel("CT: No file selected.")
        self.segPathLabel = qt.QLabel("Segmentation: No file selected.")
        self.pathLabel = qt.QLabel("No file selected.")
        self.layout.addWidget(self.pathLabel)
        self.layout.addWidget(self.ctPathLabel)
        self.layout.addWidget(self.segPathLabel)

        # button
        self.loadCTButton = qt.QPushButton("[1] : Get CT Node")
        self.addPointButton = qt.QPushButton("Manual starting Point")
        self.selectbranchesButton = qt.QPushButton("[2]:Select branches")
        self.analysypcatButton = qt.QPushButton("[3]:Analysis PCAT")
        self.sensitivityButton = qt.QPushButton("Research: Sensitivity analysis")
        self.clearButton = qt.QPushButton("Clear All")
        self.clearButton2 = qt.QPushButton("Clear (except CT)")
        self.resetViewButton = qt.QPushButton("Reset slice views")
        self.backButton = qt.QPushButton("Back to Coronary Centerline Cross Section")
        self.showInflammationButton = qt.QPushButton("Show PCAT inflammation")

        #checkbox
        self.saveOverlayCheckBox = qt.QCheckBox("Save Overlay Images")
        self.saveOverlayCheckBox.checked = False
        
        #radio
        self.sceneRadioButton = qt.QRadioButton("Scene")
        self.dialogRadioButton = qt.QRadioButton("Dialog") 
        self.sceneRadioButton.checked = True
        
        self.singleRadio = qt.QRadioButton("Single")
        self.branchRadio = qt.QRadioButton("Branched")
        self.singleRadio.checked = True
        
        #CT Volume selector 
        ctLabel = qt.QLabel("Select CT Volume (from Scene)")
        ctLabel.setStyleSheet("font-weight: bold;")
        
        self.ctSelector = slicer.qMRMLNodeComboBox()
        self.ctSelector.nodeTypes = ["vtkMRMLScalarVolumeNode"]
        self.ctSelector.selectNodeUponCreation = False
        self.ctSelector.addEnabled = False
        self.ctSelector.removeEnabled = False
        self.ctSelector.noneEnabled = True
        self.ctSelector.setMRMLScene(slicer.mrmlScene)
        
        #segmentation selector
        segLabel = qt.QLabel("Select Segmentation (from Scene)")
        segLabel.setStyleSheet("font-weight: bold;")
        
        #get segment name from Segmentation
        self.segmentSelector = slicer.qMRMLSegmentSelectorWidget()
        self.segmentSelector.setMRMLScene(slicer.mrmlScene)
        self.segmentSelector.setToolTip("Select segment to process")
              
        #Coronary artery selection
        arteryLabel = qt.QLabel("Target coronary artery")
        arteryLabel.setStyleSheet("font-weight: bold;")
        
        # artery selection
        self.rcaRadio = qt.QRadioButton("RCA")
        self.ladRadio = qt.QRadioButton("LAD")
        self.LcxRadio = qt.QRadioButton("LCX")
        self.rcaRadio.setChecked(True)
        
        # ButtonGroup（）
        self.arteryButtonGroup = qt.QButtonGroup()
        self.arteryButtonGroup.addButton(self.rcaRadio)
        self.arteryButtonGroup.addButton(self.ladRadio)
        self.arteryButtonGroup.addButton(self.LcxRadio)
        
        # pcat range start mm slider
        self.startSlider = slicer.qMRMLSliderWidget()
        self.startSlider.minimum = 0
        self.startSlider.maximum = 100
        self.startSlider.singleStep = 1
        self.startSlider.decimals = 1
        self.startSlider.valueChanged.connect(self.onStartSliderChanged)
        
        #  pcat range end mm slider
        self.endSlider = slicer.qMRMLSliderWidget()
        self.endSlider.minimum = 0
        self.endSlider.maximum = 150
        self.endSlider.singleStep = 1
        self.endSlider.decimals = 1
        self.endSlider.valueChanged.connect(self.onEndSliderChanged)
                
        # range default
        self.setDefaultPCATRange()
        
        # rayout
        formLayout = qt.QFormLayout()
        formLayout.setLabelAlignment(qt.Qt.AlignLeft)
        formLayout.setFormAlignment(qt.Qt.AlignLeft | qt.Qt.AlignTop)
        formLayout.setHorizontalSpacing(8)
        formLayout.setVerticalSpacing(6)
        
        label = qt.QLabel("Load data from")
        label.setStyleSheet("font-weight: bold;")
        self.loadButtonGroup = qt.QButtonGroup()
        self.loadButtonGroup.addButton(self.sceneRadioButton)
        self.loadButtonGroup.addButton(self.dialogRadioButton)
        radioLayout = qt.QHBoxLayout()
        radioLayout.addWidget(self.sceneRadioButton)
        radioLayout.addWidget(self.dialogRadioButton)
        radioLayout.addStretch(1)
        formLayout.addRow(label, radioLayout)
        
        label = qt.QLabel("Segment data")
        label.setStyleSheet("font-weight: bold;")
        self.branchTypeGroup = qt.QButtonGroup()
        self.branchTypeGroup.addButton(self.singleRadio)
        self.branchTypeGroup.addButton(self.branchRadio)
        radioLayout = qt.QHBoxLayout()
        radioLayout.addWidget(self.singleRadio)
        radioLayout.addWidget(self.branchRadio)
        radioLayout.addStretch(1)
        formLayout.addRow(label, radioLayout)
        
        #Target coronary artery (GroupBox)
        arteryWidget = qt.QWidget()
        arteryLayout = qt.QHBoxLayout(arteryWidget)
        arteryLayout.setContentsMargins(0, 0, 0, 8)
        arteryLayout.setSpacing(12)
        arteryLayout.addWidget(self.rcaRadio)
        arteryLayout.addWidget(self.ladRadio)
        arteryLayout.addWidget(self.LcxRadio)
        arteryLayout.addStretch(1)  
        
        label = qt.QLabel("Target coronary artery")
        label.setStyleSheet("font-weight: bold;")
        formLayout.addRow(label, arteryWidget)
        
        label = qt.QLabel("Select CT Volume")
        label.setStyleSheet("font-weight: bold;")
        formLayout.addRow(label, self.ctSelector)
        
        label = qt.QLabel("Select Segmentation")
        label.setStyleSheet("font-weight: bold;")
        formLayout.addRow(label, self.segmentSelector)
        
        label = qt.QLabel("")
        label.setStyleSheet("font-weight: bold;")
        formLayout.addRow(label, self.loadCTButton)

        
           
        pcatTitle = qt.QLabel("PCAT range")
        pcatTitle.setStyleSheet("font-weight: bold;")
        formLayout.addRow(pcatTitle, qt.QWidget())  
        
        formLayout.addRow("                Start (mm)", self.startSlider)
        formLayout.addRow("                  End (mm)", self.endSlider)
        
        label = qt.QLabel("")
        label.setStyleSheet("font-weight: bold;")
        formLayout.addRow(label, self.selectbranchesButton)
        
        label = qt.QLabel("")
        label.setStyleSheet("font-weight: bold;")
        formLayout.addRow(label, self.analysypcatButton)
        formLayout.addRow("", self.sensitivityButton)
        formLayout.addItem(qt.QSpacerItem(0, 8, qt.QSizePolicy.Minimum, qt.QSizePolicy.Fixed))
        
        self.pcatTitleLabel = qt.QLabel("PCAT HU:")
        self.pcatTitleLabel.setStyleSheet("font-size: 14px; font-weight: bold;")
        self.pcatValueLabel = qt.QLabel("")
        self.pcatValueLabel.setStyleSheet("font-size: 14px; font-weight: bold;")
        self.pcatValueLabel.setTextInteractionFlags(qt.Qt.TextSelectableByMouse)
        self.pcatValueLabel.setFrameStyle(qt.QFrame.Panel | qt.QFrame.Sunken)
        self.pcatValueLabel.setLineWidth(1)
        self.pcatValueLabel.setAlignment(qt.Qt.AlignRight | qt.Qt.AlignVCenter)
        #self.pcatValueLabel.setMaximumWidth(120)
        formLayout.addRow(self.pcatTitleLabel, self.pcatValueLabel)
        
        formLayout.addItem(qt.QSpacerItem(0, 16, qt.QSizePolicy.Minimum, qt.QSizePolicy.Fixed))
        
        label = qt.QLabel("Option")
        label.setStyleSheet("font-weight: bold;")
        formLayout.addRow(label, self.showInflammationButton)
     
        label = qt.QLabel("")
        label.setStyleSheet("font-weight: bold;")
        formLayout.addRow(label, self.addPointButton)
        formLayout.addRow(label, self.resetViewButton)
        formLayout.addRow(label, self.clearButton)
        formLayout.addRow(label, self.clearButton2)
        formLayout.addRow(label, self.backButton)

        self.layout.addLayout(formLayout)

        # connect signal
        self.loadCTButton.connect("clicked(bool)", self.onLoadCT)
        self.selectbranchesButton.connect("clicked(bool)", self.onSelect_branches)
        self.analysypcatButton.connect("clicked(bool)", self.onAnalysys_pcat)
        self.sensitivityButton.connect("clicked(bool)", self.onSensitivityBatch)
        self.resetViewButton.connect("clicked()",self.onResetViewButtonClicked)
        self.addPointButton.connect("clicked(bool)", self.onEnableMarkups)
        self.clearButton.clicked.connect(self.onClearAllNodes)
        self.clearButton2.clicked.connect(self.onClearNodes_except_CT)
        self.rcaRadio.toggled.connect(self.onArteryChanged)
        self.ladRadio.toggled.connect(self.onArteryChanged)
        self.LcxRadio.toggled.connect(self.onArteryChanged)
        self.showInflammationButton.connect('clicked(bool)', self.onShowInflammation)
        self.backButton.connect("clicked()",self.onBackButtonClicked)
        
        self.layout.addStretch(1)
        self.parent.layout().addLayout(self.layout)
#%% Reset every time you change modules      
    def resetWidgetState(self):    
        
        self.ctNode = None
        self.segmentationNode=None
        self.segNode = None
        self.seg2Node = None
        self.PCAT_seg_filtered = None
        self.fat_segmentId=None
        self.coronary_artery_name = "RCA"
        self.caseNodeIDs = []
        self.caseNodeIDs_2 = []
        self.keepIDs=[]
        self.coordinates = []
        self.ct_file_path = None
        self.ct_file_name = None
        self.selected_ids=None
        self.total_selected_length=None
        self.save_dir_output=None
        self.save_dir=None
        self.mergedCenterlines=None
        self.cell_pt =None
        self.coord_mm = {}
        self.coord_voxel = {}
        self.default_branch_id= []
        self.selected_ids = []
        self.textActors = []
        
    def setCaseNodeIDs(self, nodeIDs,nodeIDs_2):
        self.caseNodeIDs = list(nodeIDs)
        self.caseNodeIDs_2 = list(nodeIDs_2)   
   
    def clearCaseNodes(self,caseNodeIDs, keepNodeIDs=None):
    
        keepNodeIDs = set(keepNodeIDs or [])
    
        for nodeID in list(caseNodeIDs):
            if nodeID in keepNodeIDs:
                continue
    
            node = slicer.mrmlScene.GetNodeByID(nodeID)
            if node:
                slicer.mrmlScene.RemoveNode(node)
    
        # Re-register only the remaining items
        caseNodeIDs = [
            nid for nid in caseNodeIDs
            if slicer.mrmlScene.GetNodeByID(nid)
        ]   
            
#%%%    signals
    #[1] : Get CT Node button scene or dialog   
    def onLoadCT(self):
        if self.sceneRadioButton.checked:
            self.ctNode = self.ctSelector.currentNode()
            if self.ctNode is None:
                slicer.util.errorDisplay("No CT Volume selected.")
                return
        
            self.ctPathLabel.setText(f"CT (Scene): {self.ctNode.GetName()}")
        
            slicer.util.setSliceViewerLayers(background=self.ctNode)
            storageNode = self.ctNode.GetStorageNode()
            if storageNode and storageNode.GetFileName():
                self.ct_file_path = storageNode.GetFileName()
                self.ct_file_name = os.path.basename(self.ct_file_path)
            else:
                
                self.ct_file_path = None
                self.ct_file_name = self.ctNode.GetName()
            print("--Loaded CT")
        else:
            filePath = qt.QFileDialog.getOpenFileName(
            None,
            "Select CT image file",
            "",
            "Image files (*.nii *.nii.gz *.nrrd *.mha *.mhd *.dcm);;All files (*)"
            )
    
            if not filePath:
                slicer.util.infoDisplay("No CT file selected.")
                return
    
            self.ctPathLabel.setText(f"CT: {filePath}")
    
            try:
                self.ctNode = slicer.util.loadVolume(filePath)
                if self.ctNode:
                    slicer.util.setSliceViewerLayers(background=self.ctNode)
                    slicer.app.layoutManager().resetSliceViews()
                    slicer.app.layoutManager().resetThreeDViews()
                else:
                    slicer.util.errorDisplay("Failed to load CT image.")
                
                self.ct_file_path = filePath
                self.ct_file_name = os.path.basename(filePath)
            except Exception as e:
                slicer.util.errorDisplay(f"Error loading CT file:\n{str(e)}")    
                
            self.caseNodeIDs.append(self.ctNode.GetID())
            self.keepIDs.append(self.ctNode.GetID())

            print("--Loaded CT")
               
    
#%%   radio button
    def onArteryChanged(self):
        if self.rcaRadio.isChecked():
            self.coronary_artery_name = "RCA"
        elif self.ladRadio.isChecked():
            self.coronary_artery_name = "LAD"
        elif self.LcxRadio.isChecked():
            self.coronary_artery_name = "LCX"
        
        self.setDefaultPCATRange()
        
    def setDefaultPCATRange(self):
        if self.coronary_artery_name == "RCA":
            self.start_mm = 10
            self.end_mm = 50
    
        elif self.coronary_artery_name in ["LCA", "LCX"]:
            self.start_mm = 0
            self.end_mm = 40
    
        else:
            self.start_mm = 0
            self.end_mm = 40
    
        # Reflected on slider
        self.startSlider.value = self.start_mm
        self.endSlider.value = self.end_mm
        
    def onStartSliderChanged(self, value):
        self.start_mm = value
        if self.start_mm > self.end_mm:
            self.end_mm = self.start_mm
            self.endSlider.value = self.end_mm
            
    def onEndSliderChanged(self, value):
        self.end_mm = value
        if self.end_mm < self.start_mm:
            self.start_mm = self.end_mm
            self.startSlider.value = self.start_mm
            
#%%    #view reset button
    def onResetViewButtonClicked(self):
        lm = slicer.app.layoutManager()
        lm.sliceWidget("Red").sliceLogic().GetSliceNode().SetOrientationToAxial()
        lm.sliceWidget("Green").sliceLogic().GetSliceNode().SetOrientationToCoronal()
        lm.sliceWidget("Yellow").sliceLogic().GetSliceNode().SetOrientationToSagittal()
        
#%%    #goto cccs module   
    def onBackButtonClicked(self):
        ###slicer.util.reloadScriptedModule("CoronaryCenterlineCrossSection")  this is forced
        ccWidget = slicer.modules.coronarycenterlinecrosssection.widgetRepresentation().self()
        ccWidget.logic.reset()
        ccWidget.resetWidgetState()
        slicer.util.selectModule("CoronaryCenterlineCrossSection")

#%% Place the starting point
    def onEnableMarkups(self):
        # Get or create an existing Markups node
        markupsNode = slicer.mrmlScene.GetFirstNodeByName("PickedPoints")
        if not markupsNode:
            markupsNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLMarkupsFiducialNode", "PickedPoints")
    
        # get Interaction Node 
        interactionNode = slicer.mrmlScene.GetNodeByID("vtkMRMLInteractionNodeSingleton")
    
        # Set this node as the current Place target
        interactionNode.SetCurrentInteractionMode(interactionNode.Place)

        # Specify Markups as the placement target
        slicer.modules.markups.logic().SetActiveListID(markupsNode)
    def clearBranchTextActors(self):

        layoutManager = slicer.app.layoutManager()
    
        for viewIndex in range(layoutManager.threeDViewCount):
    
            threeDView = layoutManager.threeDWidget(
                viewIndex
            ).threeDView()
    
            renderers = threeDView.renderWindow().GetRenderers()
            renderers.InitTraversal()
    
            for _ in range(renderers.GetNumberOfItems()):
    
                renderer = renderers.GetNextItem()
    
                for actor in self.textActors:
                    renderer.RemoveActor(actor)
    
            threeDView.renderWindow().Render()
    
        self.textActors = []    
#%% Clear node
    def onClearAllNodes(self):

        # Remove branch text actors
        self.clearBranchTextActors()
    
        # Clear all MRML nodes
        slicer.mrmlScene.Clear(0)
    
        # Reset internal variables
        self.resetWidgetState()
    
        # Reset GUI
        self.ctPathLabel.setText("CT: No file selected.")
        self.segPathLabel.setText("Segmentation: No file selected.")
        self.pathLabel.setText("No file selected.")
        self.pcatValueLabel.setText("")
    
        self.rcaRadio.setChecked(True)
        self.setDefaultPCATRange()
    
        # Reset views and camera
        layoutManager = slicer.app.layoutManager()
        layoutManager.resetSliceViews()
        layoutManager.resetThreeDViews()
    
        print("All nodes, actors and internal states cleared.")
            
    def onClearNodes_except_CT(self):

        self.clearBranchTextActors()
    
        self.clearCaseNodes(
            caseNodeIDs=self.caseNodeIDs_2,
            keepNodeIDs=self.keepIDs
        )
    
        # Reset analysis state
        self.default_branch_id = []
        self.selected_ids = []
        self.coordinates = []
        self.coord_mm = {}
        self.coord_voxel = {}
        self.total_selected_length = None
        self.mergedCenterlines = None
        self.PCAT_seg_filtered = None
        self.fat_segmentId = None
    
        self.pcatValueLabel.setText("")
    
        slicer.app.layoutManager().resetThreeDViews()
    
        print("Analysis state cleared. CT retained.")    

#%% inflammatino2jpeg
    def onShowInflammation(self):
        volumeNode = self.ctNode
        segmentationNode = self.PCAT_seg_filtered
        fatID =self.fat_segmentId
        
        if segmentationNode is None:
            slicer.util.errorDisplay("No segmentationNode.")
            return
        
        if segmentationNode is None:
            slicer.util.errorDisplay("No segmentation available.")
            return
    
        pcatSegID = fatID
        if pcatSegID is None:
            slicer.util.errorDisplay("PCAT_fat segment not found. Run Step 2 first.")
            return
    
        #
        #Convert the original CT image into an RGB image with only the PCAT part colored.
        #
        coloredNode = self.logic.createColorizedOriginal(
            volumeNode,
            segmentationNode,
            pcatSegID
        )
    
        #
        # Display in SliceView (Colored CT in Foreground)
        #
        lm = slicer.app.layoutManager()
        for viewName in lm.sliceViewNames():
            sv = lm.sliceWidget(viewName).sliceLogic()
            sv.GetSliceCompositeNode().SetBackgroundVolumeID(volumeNode.GetID())
            sv.GetSliceCompositeNode().SetForegroundVolumeID(coloredNode.GetID())
            sv.GetSliceCompositeNode().SetForegroundOpacity(1.0)  
    
        slicer.util.infoDisplay("PCAT-colored CT image created and displayed.")
     
#%%
    def BranchSelectionAccepted(self, selected_ids, total_selected_length):
        self.selected_ids = selected_ids
        self.total_selected_length = total_selected_length

        print("--Selected branch IDs:", self.selected_ids)
        print("--Total length:", self.total_selected_length)
    
#%% selectbranch button
    def onSelect_branches(self):
        self.clearBranchTextActors()
        # Reset previous branch selection and centerline data
        self.default_branch_id = []
        self.selected_ids = []
        self.coordinates = []
        self.coord_mm = {}
        self.coord_voxel = {}
        self.total_selected_length = None
    
        print("step0:Analysis target =", self.coronary_artery_name)
        if self.dialogRadioButton.checked:
            
        
            filePath = qt.QFileDialog.getOpenFileName(
                None,
                "Select segmentation file",
                "",
                "Segmentation files (*.seg.nrrd *.nii *.nii.gz *.nrrd);;All files (*)"
            )
    
            if not filePath:
                slicer.util.infoDisplay("No segmentation file selected.")
                return
    
            self.segPathLabel.setText(f"Segmentation: {filePath}")
        
        referenceVolumeNode = self.ctNode  
        
        ijkToRas = vtk.vtkMatrix4x4()
        referenceVolumeNode.GetIJKToRASMatrix(ijkToRas)
        
        affine = np.array([
            [ijkToRas.GetElement(r, c) for c in range(4)]
            for r in range(4)])
                
        
        endpointName = "Endpoints"
        endpointmodelName = "Endptmodel"
        centermodelName = "Model"
        voronoimodelName = "Voronoi"
        centertableName = "Properties"
        centercurveName = "　  cc"
        
        # save folder
        base_dir = os.path.expanduser("~")
        self.save_dir_output = os.path.join(
            base_dir, "SlicerPcatMeasure", "output"
        )
        
        # If the folder does not exist, create it
        os.makedirs(self.save_dir_output, exist_ok=True)
        safe_ct_name = self.logic.sanitize_filename(self.ct_file_name)
        safe_ct_name = safe_ct_name.replace(".", "_")

        
        self.save_dir = os.path.join(self.save_dir_output, safe_ct_name)
        os.makedirs(self.save_dir, exist_ok=True)
        
        # file path
        save_path = os.path.join(self.save_dir, "01_inputSurfacePolyData.vtk")
        # Slicer add node
        endpointModelNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLModelNode", endpointmodelName)
        centerlineModelNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLModelNode", centermodelName)
        voronoiModelNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLModelNode", voronoimodelName)
        centerlinePropertiesTableNode =  slicer.mrmlScene.AddNewNodeByClass("vtkMRMLTableNode" ,centertableName)
        centerlineCurveNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLMarkupsCurveNode", centercurveName)
        self.caseNodeIDs.append(endpointModelNode.GetID())
        self.caseNodeIDs.append(centerlineModelNode.GetID())
        self.caseNodeIDs.append(voronoiModelNode.GetID())
        self.caseNodeIDs.append(centerlinePropertiesTableNode.GetID())
        self.caseNodeIDs.append(centerlineCurveNode.GetID())

        #Hide Sphere
        #centerlineCurveNode.GetDisplayNode().SetVisibility(False)

        # Step1: Load Segmentation: From Path to 'vtkMRMLSegmentationNode' type        
        print("step1:Load Segmentation")
      
        if self.sceneRadioButton.checked:
            self.segmentationNode = self.segmentSelector.currentNode()
            if self.segmentationNode is None:
                slicer.util.errorDisplay("Segmentation no selected")
                return
            
            segmentID = self.segmentSelector.currentSegmentID()
            if not segmentID:
                slicer.util
        else:
            seg_path=filePath
            self.segmentationNode = slicer.util.loadSegmentation(seg_path)
            # Set to SegmentSelector when loading a file
            self.segmentSelector.setSegmentationNode(self.segmentationNode)
            segmentID = self.segmentSelector.currentSegmentID()
            if not segmentID:
                
                segmentation = self.segmentationNode.GetSegmentation()
                if segmentation.GetNumberOfSegments() == 0:
                    slicer.util.errorDisplay("No segments in segmentation")
                    return
                segmentID = segmentation.GetNthSegmentID(0)

        # Step2: SegmentationNode to vtkPolyData
        print("step2:SegmentationNode to vtkPolyData")
        inputSurfacePolyData = self.extractLogic.polyDataFromNode(self.segmentationNode, segmentID)
        SAVE_VTK=True
        save_poly(SAVE_VTK, inputSurfacePolyData, os.path.join(self.save_dir, f"01_inputSurfacePolyData_{self.coronary_artery_name}.vtk"))
             
        targetNumberOfPoints = 5000.0
        decimationAggressiveness = 4 
        subdivideInputSurface = False
        
        if inputSurfacePolyData.GetNumberOfPoints() == 0:
            slicer.util.errorDisplay("Input surface is empty")
            return
        preprocessedPolyData = self.extractLogic.preprocess(inputSurfacePolyData, targetNumberOfPoints, decimationAggressiveness, subdivideInputSurface)
        save_poly(SAVE_VTK, preprocessedPolyData, os.path.join(self.save_dir, f"02_preprocessedPolyData_{self.coronary_artery_name}.vtk"))
        
        # Step3: Extract Centerline Network (Approximated Centerline)
        print("step3:Extract Centerline Network")
        endPointsMarkupsNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLMarkupsFiducialNode", endpointName)
        endPointsMarkupsNode.GetDisplayNode().SetVisibility(False)
        networkPolyData = self.extractLogic.extractNetwork(preprocessedPolyData, endPointsMarkupsNode, computeGeometry=True)  # Voronoi 
        # Create Centerline Model
        endpointModelNode.SetAndObserveMesh(networkPolyData)
        self.caseNodeIDs.append(endpointModelNode.GetID())
        self.caseNodeIDs.append(endPointsMarkupsNode.GetID())

        # Step4: Get EndPoints ( AutoDetect )
        print("step4:Get EndPoints")
        #startPointPosition=None
        
        startPointPosition_list = []
        #######################################
        
        markupsNode = slicer.mrmlScene.GetFirstNodeByName("PickedPoints")
        paramNode = slicer.mrmlScene.GetFirstNodeByName("PCATParameters")
        if paramNode:
            #print("--paramNode")
    
            s = paramNode.GetParameter("CenterlineStartPointRAS")
            if not s:
                return None
            startPointPosition = np.array([float(v) for v in s.split(",")])
            
        elif markupsNode and markupsNode.GetNumberOfControlPoints() > 0:
            #print("--markupsNode")
            n = markupsNode.GetNumberOfControlPoints()
            for i in range(n):
                ras = [0.0, 0.0, 0.0]
                markupsNode.GetNthControlPointPositionWorld(i, ras)  # 
                startPointPosition_list.append(ras)
            aortaCenter = [0, 0, 0]
            startPointPosition = self.logic.closest_point(startPointPosition_list, aortaCenter)
        ####################################
        self.coordinates.append(startPointPosition)
        
        endpointPositions = self.extractLogic.getEndPoints(networkPolyData, startPointPosition) # AutoDetect the endpoints. type: List
        
        endPointsMarkupsNode.RemoveAllControlPoints()
        for position in endpointPositions:
            endPointsMarkupsNode.AddControlPoint(vtk.vtkVector3d(position))

        # Step5: Extract Centerline, Voronoi
        print("step5:Get Extract Centerline, Voronoi")
        centerlinePolyData, voronoiDiagramPolyData = self.extractLogic.extractCenterline(preprocessedPolyData, endPointsMarkupsNode)
        centerlineModelNode.SetAndObserveMesh(centerlinePolyData)          
        voronoiModelNode.SetAndObserveMesh(voronoiDiagramPolyData)  

        # Step6: Extract centerlineCurves
        print("step6:Extract centerlineCurves")
        self.mergedCenterlines, centerlineProperties, self.cell_pt = self.extractLogic.createCurveTreeFromCenterline(centerlinePolyData, centerlineCurveNode, centerlinePropertiesTableNode) 
        save_poly(SAVE_VTK, self.mergedCenterlines, os.path.join(self.save_dir,f"03_mergedCenterlines_{self.coronary_artery_name}.vtk"))
        
        
        
        
        #####################################################
        # Preliminary for the Radius Calculation in each curve
        #Get the point ID for each cell (branch).
        #Save the index list of points contained in each cell (curve unit) of mergedCenterlines.
        #Use this later to extract point sequences for each curve and associate geometric quantities.
        #####################################################
        self.ce_ll_pt_LIST = {}
        for cell in range(self.mergedCenterlines.GetNumberOfCells()):
            self.ce_ll_pt_LIST[cell] = []
            getCell = self.mergedCenterlines.GetCell(cell)
            for idx in range(getCell.GetPointIds().GetNumberOfIds()):
                pt = getCell.GetPointIds().GetId(idx)
                self.ce_ll_pt_LIST[cell].append(pt)
    
        # Step7: Extract centerlineCurve info
        print("step7:Extract and save centerlineCurve info")
        SAVE_INFO = True
        if(SAVE_INFO):
            r1 = self.mergedCenterlines.GetPointData().GetArray('Radius')
            
            self.radius_arr = vtk.util.numpy_support.vtk_to_numpy(r1)    
            
            
            with open(os.path.join(self.save_dir,f'00_centerCurve_radius_{self.coronary_artery_name}.pickle'), 'wb') as f:
                pickle.dump(self.radius_arr, f, pickle.HIGHEST_PROTOCOL)

            properties_dict = {}
            for columnName in [self.extractLogic.lengthArrayName, self.extractLogic.curvatureArrayName, self.extractLogic.torsionArrayName, self.extractLogic.tortuosityArrayName]:
                vtk_arr = centerlineProperties.GetPointData().GetArray(columnName)
                properties_dict[columnName] = vtk.util.numpy_support.vtk_to_numpy(vtk_arr)
            with open(os.path.join(self.save_dir,f'00_centerCurve_property_dict_{self.coronary_artery_name}.pickle'), 'wb') as f:
                pickle.dump(properties_dict, f, pickle.HIGHEST_PROTOCOL)
                
            with open(os.path.join(self.save_dir,f'00_centerCurve_cell_idx_{self.coronary_artery_name}.pickle'), 'wb') as f:
                pickle.dump(self.cell_pt, f, pickle.HIGHEST_PROTOCOL)

            vtk_arr = self.mergedCenterlines.GetPoints().GetData()
            array = vtk.util.numpy_support.vtk_to_numpy(vtk_arr)
            
            for cell in self.cell_pt:
                cell_array = array[self.ce_ll_pt_LIST[cell]]
                self.coord_mm[cell] = cell_array
                #self.coord_voxel[cell] = apply_affine(np.linalg.inv(affine), array[self.cell_pt[cell]])
                ras_points = array[self.cell_pt[cell]]  # (N,3) RAS
                self.coord_voxel[cell] = self.logic.rasToIjkPoints(self.ctNode, ras_points)
            with open(os.path.join(self.save_dir,f'00_centerCurve_coord_mm_{self.coronary_artery_name}.pickle'), 'wb') as f:
                pickle.dump(self.coord_mm, f, pickle.HIGHEST_PROTOCOL)
            with open(os.path.join(self.save_dir,f'00_centerCurve_coord_voxel_{self.coronary_artery_name}.pickle'), 'wb') as f:
                pickle.dump(self.coord_voxel, f, pickle.HIGHEST_PROTOCOL)

        print("step8:Auto get branch IDs")
        groupIdsArrayName = 'GroupIds'
        groupIdsArray = self.mergedCenterlines.GetCellData().GetArray(groupIdsArrayName)
    
        # Unique group ids get
        uniqueGroupIds = list(set(groupIdsArray.GetTuple1(i) for i in range(groupIdsArray.GetNumberOfTuples())))
        #uniqueGroupIds.sort()  # junnbansoroeru
        numGroups = len(uniqueGroupIds)
        
        
        
        
        total_lengths = []
        for i in range(self.mergedCenterlines.GetNumberOfCells()):
            
            points_branch = self.coord_mm[i]  # shape = (N, 3)            
            diffs = np.diff(points_branch, axis=0)
            segment_lengths = np.linalg.norm(diffs, axis=1)
            total_length = np.sum(segment_lengths)
            total_lengths.append(total_length)
        
        
        
        if self.singleRadio.checked:
            #if self.coronary_artery_name == "RCA" or "LAD" or "LCX"
            cumulative_length = 0
            for i in range(len(total_lengths)):
                cumulative_length += total_lengths[i]
                self.default_branch_id.append(i)
                
        else:
            if len(total_lengths)>1:
            
                if self.coronary_artery_name in ("LAD", "LCX"):
                    bifurcation_ids = self.logic.find_first_bifurcation(mergedCenterlines=self.mergedCenterlines,
                                                                        coord_mm=self.coord_mm,
                                                                        tol=1.0)
                    if len(bifurcation_ids) < 2:
                        raise RuntimeError("LM bifurcation not found")
                    
                    lad_root,lcx_root = self.logic.classify_LAD_LCX(branch_ids=bifurcation_ids,
                                                                     coord_mm=self.coord_mm)
                    
                if self.coronary_artery_name == "RCA":
                    cumulative_length = 0
                    for i in range(len(total_lengths)):
                        cumulative_length += total_lengths[i]
                        self.default_branch_id.append(i)
                        if cumulative_length >= 50:
                            break
                elif self.coronary_artery_name=="LAD":
                    
                    self.default_branch_id = self.logic.collect_until_length(lad_root,
                                                                       mergedCenterlines=self.mergedCenterlines,
                                                                       coord_mm=self.coord_mm,
                                                                       target_len=40.0,
                                                                       angle_th=np.deg2rad(30))
                elif self.coronary_artery_name=="LCX":
                    self.default_branch_id = self.logic.collect_until_length(lcx_root, 
                                                                       mergedCenterlines=self.mergedCenterlines,
                                                                       coord_mm=self.coord_mm,
                                                                       target_len=40.0,
                                                                       angle_th=np.deg2rad(30))
                #branch_id is the ID corresponding to the automatically selected PCAT area
            else:
                
                cumulative_length = 0
                for i in range(len(total_lengths)):
                    cumulative_length += total_lengths[i]
                    self.default_branch_id.append(i)
        #In the case of multiple branches or segmentation of LCA → LAD, LCX branches, some automatic judgment is performed.
        """
        if len(total_lengths)>1:
            
            if self.coronary_artery_name in ("LAD", "LCX"):
                bifurcation_ids = self.logic.find_first_bifurcation(mergedCenterlines=self.mergedCenterlines,
                                                                    coord_mm=self.coord_mm,
                                                                    tol=1.0)
                if len(bifurcation_ids) < 2:
                    raise RuntimeError("LM bifurcation not found")
                
                lcx_root, lad_root = self.loigc.classify_LAD_LCX(branch_ids=bifurcation_ids,
                                                                 coord_mm=self.coord_mm)
                
            if self.coronary_artery_name == "RCA":
                cumulative_length = 0
                for i in range(len(total_lengths)):
                    cumulative_length += total_lengths[i]
                    self.default_branch_id.append(i)
                    if cumulative_length >= 50:
                        break
            elif self.coronary_artery_name=="LAD":
                
                self.default_branch_id = self.collect_until_length(lad_root,
                                                                   mergedCenterlines=self.mergedCenterlines,
                                                                   coord_mm=self.coord_mm,
                                                                   target_len=40.0,
                                                                   angle_th=np.deg2rad(30))
            elif self.coronary_artery_name=="LCX":
                self.default_branch_id = self.collect_until_length(lcx_root, 
                                                                   mergedCenterlines=self.mergedCenterlines,
                                                                   coord_mm=self.coord_mm,
                                                                   target_len=40.0,
                                                                   angle_th=np.deg2rad(30))
            #branch_id is the ID corresponding to the automatically selected PCAT area
        else:
            
            cumulative_length = 0
            for i in range(len(total_lengths)):
                cumulative_length += total_lengths[i]
                self.default_branch_id.append(i)
        """                   
        print("--get branch ID is ",self.default_branch_id)
        
        
        """#manual marck up
        # get Markupsnode
        if not markupsNode:
            slicer.util.warningDisplay("No markups found. Please enable markups and place points first.")
            return
    
        n = markupsNode.GetNumberOfFiducials()
        if n == 0:
            slicer.util.warningDisplay("No points placed yet.")
            return
    
        self.coordinates = []
        for i in range(n):
            ras = [0.0, 0.0, 0.0]
            markupsNode.GetNthFiducialPosition(i, ras)
            self.coordinates.append(ras)
            print("Start point %d: R=%.2f, A=%.2f, S=%.2f",i + 1, ras[0], ras[1], ras[2])
    
        """
        
        #From the original code. Show length and ID.   VIL=>view_id_length
        group_ids = self.mergedCenterlines.GetCellData().GetArray(groupIdsArrayName)
        points = self.mergedCenterlines.GetPoints()
        vivid_colors = [(1, 0, 0),(0, 1, 0),(0, 0, 1),(1, 1, 0),(1, 0, 1),(0, 1, 1),(1, 0.5, 0),(0.5, 0, 1),
                         (1, 0, 0.5),(0.5, 0.5, 0),(0, 0.5, 1),(0, 1, 0.5),(0.5, 1, 0), (1, 0.25, 0),(0.25, 0, 1),
                        (0, 1, 0.25),(0.75, 0, 1),(1, 0, 0.75),(0.5, 1, 1),(1, 1, 0.5)]
        
        for i in range(self.mergedCenterlines.GetNumberOfCells()):
            cell_VIL = self.mergedCenterlines.GetCell(i)
            group_VIL = group_ids.GetValue(i)
            branch_id_VIL = uniqueGroupIds.index(group_VIL)
            
            # Take the difference and calculate the Euclidean distance
            points_branch_VIL  = self.coord_mm[i]  # shape = (N, 3)            
            diffs_VIL = np.diff(points_branch_VIL, axis=0)  # Difference vector between consecutive points（N-1, 3）
            segment_lengths_VIL = np.linalg.norm(diffs_VIL, axis=1)  # The length of each segment
            total_length_VIL = np.sum(segment_lengths_VIL)  #sum
         
            # Get the index of the midpoint of the branch
            mid_index_VIL = cell_VIL.GetNumberOfPoints() // 2
            point_id_VIL = cell_VIL.GetPointId(mid_index_VIL)
            position_VIL = points.GetPoint(point_id_VIL)
            
            text_source = vtk.vtkVectorText()
            text_source.SetText(f"→{branch_id_VIL} [{total_length_VIL:.1f}mm]")
            
            # Add thickness
            extrude = vtk.vtkLinearExtrusionFilter()
            extrude.SetInputConnection(text_source.GetOutputPort())
            extrude.SetExtrusionTypeToNormalExtrusion()
            extrude.SetVector(0,0,1)
            extrude.SetScaleFactor(0.5)
            extrude.Update()
            
            text_mapper = vtk.vtkPolyDataMapper()
            text_mapper.SetInputConnection(extrude.GetOutputPort())
            
            text_actor = vtk.vtkFollower()
            text_actor.SetMapper(text_mapper)
            text_actor.GetProperty().SetColor(vivid_colors[i])
            text_actor.GetProperty().SetAmbient(0.5)
            text_actor.GetProperty().SetDiffuse(0.5)
            text_actor.SetScale(2, 2, 2)
            text_actor.SetPosition(position_VIL)
            
            renderer = slicer.app.layoutManager().threeDWidget(0).threeDView().renderWindow().GetRenderers().GetFirstRenderer()
            renderer.AddActor(text_actor)
            
            camera = renderer.GetActiveCamera()
            text_actor.SetCamera(camera)
            
            # Enhanced anti-aliasing
            slicer.app.layoutManager().threeDWidget(0).threeDView().renderWindow().SetMultiSamples(8)
            renderer.ResetCameraClippingRange()
            slicer.app.layoutManager().threeDWidget(0).threeDView().renderWindow().Render()
            
            self.textActors.append(text_actor)            
                       
        print("step9:check branch")
    
        self.total_selected_length = 0.0
                
        displayNode = self.segmentationNode.GetDisplayNode()
        if displayNode:
            displayNode.SetVisibility3D(False)
        
        
        if self.singleRadio.checked:

            if not self.default_branch_id or any(
                i < 0 or i >= len(total_lengths)
                for i in self.default_branch_id
            ):
                slicer.util.errorDisplay(
                    "Invalid branch IDs. Please select branches again."
                )
                return
        
            total_selected_length = sum(total_lengths[i] for i in self.default_branch_id )

            self.BranchSelectionAccepted(self.default_branch_id, total_selected_length )

        else:
            #chexk branch ids
            showMultiCheckPopup(
                total_lengths,
                default_ids=self.default_branch_id,
                coronary_name=self.coronary_artery_name,
                onAcceptedCallback=self.BranchSelectionAccepted
            )
            
            
#%% analysys pcat
    def onSensitivityBatch(self):
        """Research-only, straight Z-axis phantom; one perturbation at a time."""
        import csv
        import json
        from datetime import datetime
        if self.ctNode is None or self.segmentationNode is None or not self.selected_ids or self.mergedCenterlines is None:
            slicer.util.errorDisplay("Run Get CT Node and Select branches first.")
            return
        if self.coronary_artery_name != "RCA" or abs(self.start_mm-10)>1e-6 or abs(self.end_mm-50)>1e-6:
            slicer.util.errorDisplay("Use RCA with range 10–50 mm for this phantom experiment.")
            return
        if self.segmentationNode.GetSegmentation().GetNumberOfSegments() != 1:
            slicer.util.errorDisplay("Use a segmentation containing only the phantom vessel.")
            return
        if self.ctNode.GetParentTransformNode() or self.segmentationNode.GetParentTransformNode():
            slicer.util.errorDisplay("Use untransformed phantom nodes.")
            return
        if len(self.selected_ids) != 1:
            slicer.util.errorDisplay("Use the straight, single-branch P01 phantom.")
            return
        pts = np.asarray(self.coord_mm[self.selected_ids[0]])
        if np.max(np.linalg.norm(pts[:, :2]-np.median(pts[:, :2],axis=0),axis=1)) > 2.0 or abs(pts[-1,2]-pts[0,2]) < 50:
            slicer.util.errorDisplay("Expected a straight approximately 60 mm Z-axis phantom.")
            return
        root = qt.QFileDialog.getExistingDirectory(None, "Select sensitivity output folder")
        if not root:
            return
        def choose_item(title, prompt, choices):
            result = qt.QInputDialog.getItem(None, title, prompt, choices, 0, False)
            if isinstance(result, (tuple, list)):
                if len(result) != 2 or not result[1]:
                    return None
                result = result[0]
            if result is None:
                return None
            value = str(result)
            return value if value in choices else None

        boundary = choose_item("Boundary", "Input vessel mask:", ["lumen", "outer_wall"])
        if boundary is None:
            return
        mode = choose_item("Experiment", "Choose experiment:", ["radius", "centerline", "origin", "all"])
        if mode is None:
            return
        root = os.path.join(str(root), str(boundary)+"_"+datetime.now().strftime("%Y%m%d_%H%M%S_%f"))
        os.makedirs(root)
        conditions = [("baseline", 0, 3.0, (0.,0.,0.), 0.)]
        if mode in ("radius", "all"):
            conditions += [("radius", p, 3*(1+p/100.), (0.,0.,0.), 0.) for p in (-20,-10,-5,5,10,20)]
        if mode in ("centerline", "all"):
            for axis in (0,1):
                for d in (-1.,-.5,-.25,.25,.5,1.):
                    shift = [0.,0.,0.]; shift[axis] = d
                    conditions.append(("centerline_"+"RA"[axis], d, 3., tuple(shift), 0.))
        if mode in ("origin", "all"):
            conditions += [("origin", d, 3., (0.,0.,0.), d) for d in (-5.,-2.,-1.,1.,2.,5.)]
        old = (self.save_dir, self.save_dir_output, self.start_mm, self.end_mm, self.caseNodeIDs, self.caseNodeIDs_2, self.PCAT_seg_filtered, self.fat_segmentId, self.saveOverlayCheckBox.checked)
        rows = []
        try:
            self.saveOverlayCheckBox.checked = False
            for i,(kind,delta,factor,shift,origin) in enumerate(conditions):
                folder = os.path.join(root, f"{i:02d}_{kind}_{delta:+g}")
                os.makedirs(folder)
                self.save_dir = self.save_dir_output = folder
                self.start_mm, self.end_mm = 10+origin, 50+origin
                self.caseNodeIDs, self.caseNodeIDs_2 = [], []
                before = {n.GetID() for n in slicer.util.getNodesByClass("vtkMRMLNode")}
                row = dict(boundary=str(boundary), experiment=kind, perturbation=delta, radius_factor=factor, shift_R=shift[0], shift_A=shift[1], shift_S=shift[2], origin_shift_mm=origin, start_mm=self.start_mm, end_mm=self.end_mm, folder=os.path.basename(folder), status="OK", error="", SlicerVersion=str(slicer.app.applicationVersion), ExtensionVersion=EXTENSION_VERSION)
                try:
                    result = self.onAnalysys_pcat(radius_factor=factor, centerline_shift=shift)
                    if not isinstance(result, dict):
                        raise RuntimeError("PCAT analysis did not return a result dictionary")
                    row.update(result)
                    if result["pcat_hu"] is None or not np.isfinite(result["pcat_hu"]):
                        raise RuntimeError("No valid PCAT attenuation")
                except Exception as exc:
                    row.update(status="ERROR", error=str(exc))
                    logging.exception("Sensitivity condition failed")
                finally:
                    for n in list(slicer.util.getNodesByClass("vtkMRMLNode")):
                        if n.GetID() not in before and n.GetScene() is not None:
                            slicer.mrmlScene.RemoveNode(n)
                rows.append(row)
                with open(os.path.join(folder,"condition.json"),"w",encoding="utf-8") as f:
                    json.dump(row,f,indent=2)
                keys = list(dict.fromkeys(k for r in rows for k in r))
                with open(os.path.join(root,"sensitivity_summary.csv"),"w",newline="",encoding="utf-8-sig") as f:
                    w=csv.DictWriter(f,fieldnames=keys); w.writeheader(); w.writerows(rows)
                if i == 0 and row["status"] != "OK":
                    break
        finally:
            (self.save_dir, self.save_dir_output, self.start_mm, self.end_mm, self.caseNodeIDs, self.caseNodeIDs_2, self.PCAT_seg_filtered, self.fat_segmentId, self.saveOverlayCheckBox.checked) = old
        slicer.util.infoDisplay(f"Sensitivity results: {root}\nSuccessful: {sum(r['status']=='OK' for r in rows)}/{len(conditions)}")

    def onAnalysys_pcat(self, checked=False, *, radius_factor=3.0, centerline_shift=(0.,0.,0.)):

        
        params = {"ExtensionVersion": EXTENSION_VERSION,
                  "PCAT_Start_mm": float(self.start_mm),
                  "PCAT_End_mm": float(self.end_mm),
                  "RadiusFactor": float(radius_factor),
                  "SelectedBranchIDs": str(self.selected_ids)}
        coords = ["N/A"] * 3
        try:
            result = self._analyse_pcat_impl(radius_factor=radius_factor,
                                             centerline_shift=centerline_shift,
                                             csv_params=params, csv_coords=coords)
        except Exception as exc:
            params.update(MeasurementStatus="ERROR", ErrorMessage=str(exc))
            try:
                self._write_pcat_csv(None, coords, params)
            except Exception:
                logging.exception("Could not record failed PCAT measurement")
            raise
        self._write_pcat_csv(result["pcat_hu"], coords, params)
        return result

    def _write_pcat_csv(self, mean_hu, coords, params):
        appendMeanToCSV(os.path.join(self.save_dir_output, "PCAT_mean_CT_v3.csv"),
                        self.ct_file_name, self.coronary_artery_name, mean_hu,
                        *coords, measurement_parameters=params, volumeNode=self.ctNode)

    def _analyse_pcat_impl(self, *, radius_factor, centerline_shift, csv_params, csv_coords):
        #Concatenate the coordinates of the centerline of the branch selected by selectedIDS
        points_culmulative_mm =  np.concatenate([self.coord_mm[i] for i in self.selected_ids], axis=0)
        points_culmulative_voxel =  np.concatenate([self.coord_voxel[i] for i in self.selected_ids], axis=0)
        
        ###############################
        #coordinates:RAS or LAS
        #points_culmulative_voxel:IJK  need convert
        ###############################
        #Convert markup coordinates to RAS
        ras_point = self.coordinates[0]  # [-14.61, 204.66, 105.45]
        
        # Get RAS → IJK matrix
        rasToIJK = vtk.vtkMatrix4x4()
        self.ctNode.GetRASToIJKMatrix(rasToIJK)
        
        # Calculation in homogeneous coordinates
        ijk_h = [0, 0, 0, 1]
        rasToIJK.MultiplyPoint([ras_point[0], ras_point[1], ras_point[2], 1], ijk_h)
        
        # The first three are IJK
        ijk = ijk_h[:3]
        
        # Convert to an integer
        ijk_int = [round(v) for v in ijk]
        csv_coords[:] = ijk_int
        
        #RAS 
        #start_corrdinate=cal_start_point(coordinates[0],points_culmulative_voxel) 
        
        #IJK　
        start_corrdinate=cal_start_point(ijk_int,points_culmulative_voxel)
        
        points_culmulative=points_culmulative_mm[start_corrdinate:,:]
       
        # Difference vector for each point
        diffs_culmulative = np.diff(points_culmulative, axis=0)  # (N-1, 3)

        # Length of each section
        segment_lengths_culmulative = np.linalg.norm(diffs_culmulative, axis=1)  # (N-1,)

        # Accumulative distance array: with leading zeros [0, d1, d1+d2, ...]
        cumulative_distances = np.insert(np.cumsum(segment_lengths_culmulative), 0, 0.0)  # shape = (N,)
        
        if self.coronary_artery_name=="RCA":
            mask_PCAT = (cumulative_distances >= self.start_mm) & (cumulative_distances <= self.end_mm)
            
        else:
            mask_PCAT = (cumulative_distances >= self.start_mm) & (cumulative_distances <= self.end_mm)
            
        # First, extract the point id list of each branch in order.
        lists = [self.ce_ll_pt_LIST[bid] for bid in self.selected_ids]
        point_ids = np.array([pid for sublist in lists for pid in sublist])  
        
        
        points_vtk_array = self.mergedCenterlines.GetPoints().GetData()
        self.points_np = vtk.util.numpy_support.vtk_to_numpy(points_vtk_array)
        
        point_ids_after_start_selected_=point_ids[start_corrdinate:]
        
        
        selected_ids2 = point_ids_after_start_selected_[mask_PCAT]

        cumulative_distance_mask=cumulative_distances[mask_PCAT]
        if selected_ids2.shape[0] < 2:
            raise ValueError("need two point data")
        
        new_points = vtk.vtkPoints()
        new_lines = vtk.vtkCellArray()
                             
        
        id_map = {}  
        for i, pid in enumerate(selected_ids2):
            coord = self.points_np[pid] + np.asarray(centerline_shift, dtype=float)
            new_points.InsertNextPoint(coord)
            id_map[pid] = i    
            
        
        line = vtk.vtkPolyLine()
        line.GetPointIds().SetNumberOfIds(len(selected_ids2))
        for i in range(len(selected_ids2)):
            line.GetPointIds().SetId(i, i)
        new_lines.InsertNextCell(line)
        new_polydata = vtk.vtkPolyData()
        new_polydata.SetPoints(new_points)
        new_polydata.SetLines(new_lines)
        writer = vtk.vtkPolyDataWriter()
        if self.coronary_artery_name=="RCA":

            writer.SetFileName(os.path.join(self.save_dir,f"04_branch{self.selected_ids}_{self.coronary_artery_name}_{self.start_mm:g}to{self.end_mm:g}mm.vtk"))
        else:
            writer.SetFileName(os.path.join(self.save_dir,f"04_branch{self.selected_ids}_{self.coronary_artery_name}_0to40mm.vtk"))
        writer.SetInputData(new_polydata)
        writer.Write()
        
        #extract pcat 2
        print("step10:create artery & PCAT")
        radius_data=self.radius_arr
        cell_id_data=self.cell_pt
        lists = [cell_id_data[bid] for bid in self.selected_ids]
        branch_id_list = np.array([pid for sublist in lists for pid in sublist])  
        branch_0_coords_all = self.points_np[branch_id_list]
        branch_0_radius_all = radius_data[branch_id_list]
        branch_0_coords=branch_0_coords_all[start_corrdinate:,:]
        branch_0_radius=branch_0_radius_all[start_corrdinate:]
        
        branch_0_coords_PCAT=branch_0_coords[mask_PCAT]
        branch_0_radius_PCAT=branch_0_radius[mask_PCAT]
        branch_0_coords_PCAT = branch_0_coords_PCAT + np.asarray(centerline_shift, dtype=float)  
        
        
        #RAS → IJK
        ras_to_ijk = vtk.vtkMatrix4x4()
        self.ctNode.GetRASToIJKMatrix(ras_to_ijk)
        
        def ras_to_ijk_np(points_ras):
            ijk_list = []
            for p in points_ras:
                dst = [0,0,0,0]
                vtk.vtkMatrix4x4.MultiplyPoint(ras_to_ijk, [p[0], p[1], p[2], 1], dst)
                ijk_list.append(dst[:3])
            return np.round(np.array(ijk_list)).astype(int)
        
        coord_voxel = ras_to_ijk_np(branch_0_coords_PCAT)
                
                            
        #Create blood vessels and PCAT regions according to radius.
        import inspect
        tube_polydata = create_curved_cylinder_mask(branch_0_coords_PCAT, branch_0_radius_PCAT*radius_factor)
        # Check that it is not 0
        print("--Tube Points(not zero):", tube_polydata.GetNumberOfPoints())  
        if tube_polydata.GetNumberOfPoints() == 0:
            raise ValueError("Tube Points zero")
             
        writer = vtk.vtkPolyDataWriter()
        writer.SetFileName(os.path.join(self.save_dir,f"05_{self.coronary_artery_name}_PCAT_Coronary_Wall.vtk"))
        writer.SetInputData(tube_polydata)
        writer.Write()
                        
        print("step11:extract PCAT area")
        
        # tube_polydata is RAS corrdinate PolyData
        modelNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLModelNode")
        modelNode.SetAndObservePolyData(tube_polydata)
        modelNode.SetName("seg_artery_PCAT")
        
        segNode_artery_PCAT = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", "Artery_seg")
        segNode_artery_PCAT.CreateDefaultDisplayNodes()
        segNode_artery_PCAT.SetReferenceImageGeometryParameterFromVolumeNode(self.ctNode)
        slicer.modules.segmentations.logic().ImportModelToSegmentationNode(modelNode, segNode_artery_PCAT)         
        # Combine the two into a new SegmentationNode
        seg_artery=self.segmentationNode
        mergedSeg = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", "MergedSeg")
        mergedSeg.CreateDefaultDisplayNodes()
        mergedSeg.SetReferenceImageGeometryParameterFromVolumeNode(self.ctNode)
        
        logic = slicer.modules.segmentations.logic()
        
        # A -> LabelMap
        labelA = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
        try:
            logic.ExportAllSegmentsToLabelmapNode(seg_artery, labelA, self.ctNode)
        except Exception:
            logic.ExportVisibleSegmentsToLabelmapNode(seg_artery, labelA, self.ctNode)
        
        # B -> LabelMap
        labelB = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
        try:
            logic.ExportAllSegmentsToLabelmapNode(segNode_artery_PCAT, labelB, self.ctNode)
        except Exception:
            logic.ExportVisibleSegmentsToLabelmapNode(segNode_artery_PCAT, labelB, self.ctNode)

        logic.ImportLabelmapToSegmentationNode(labelA, mergedSeg)
        seg = mergedSeg.GetSegmentation()
        segmentIdA = seg.GetNthSegmentID(seg.GetNumberOfSegments() - 1)

        # labelB ->  mergedSeg 
        logic.ImportLabelmapToSegmentationNode(labelB, mergedSeg)
        segmentIdB = seg.GetNthSegmentID(seg.GetNumberOfSegments() - 1)

        # mergedSeg segment list
        ids = seg.GetSegmentIDs()

        workSeg_sub = self.logic.cloneSegmentation(mergedSeg, "work_PCAT_subtract",self.ctNode)
        
        self.logic.subtractSegment(workSeg_sub,self.ctNode,segmentIdB,segmentIdA)
        
        PCAT_seg = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", "PCAT_seg")
        PCAT_seg.CreateDefaultDisplayNodes()

        PCAT_seg.SetReferenceImageGeometryParameterFromVolumeNode(self.ctNode)
        
        labelNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode", "tempLabel_sub")
        
        slicer.modules.segmentations.logic().ExportSegmentsToLabelmapNode(workSeg_sub,[segmentIdB],labelNode,self.ctNode)
        
        slicer.modules.segmentations.logic().ImportLabelmapToSegmentationNode(labelNode,PCAT_seg)
        
        # for cleanup
        self.caseNodeIDs_2.append(PCAT_seg.GetID())
        self.caseNodeIDs.append(segNode_artery_PCAT.GetID())
        self.caseNodeIDs.append(labelNode.GetID())
        self.caseNodeIDs.append(workSeg_sub.GetID())
        self.caseNodeIDs.append(modelNode.GetID())
      
        workSeg_int = self.logic.cloneSegmentation(mergedSeg, "work_PCAT_intersect",self.ctNode)
        self.caseNodeIDs.append(workSeg_int.GetID())

        self.logic.intersectSegment(workSeg_int,self.ctNode,segmentIdB,segmentIdA)
        
        PCAT_artery_seg = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentationNode", "PCAT_artery_seg")
        PCAT_artery_seg.CreateDefaultDisplayNodes()

        PCAT_artery_seg.SetReferenceImageGeometryParameterFromVolumeNode(self.ctNode)
        
        labelNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode", "tempLabel_int")
        
        slicer.modules.segmentations.logic().ExportSegmentsToLabelmapNode(workSeg_int,[segmentIdB],labelNode,self.ctNode)
        
        slicer.modules.segmentations.logic().ImportLabelmapToSegmentationNode(labelNode,PCAT_artery_seg)
        
        # for cleanup
        self.caseNodeIDs.append(PCAT_artery_seg.GetID())
        self.caseNodeIDs.append(labelNode.GetID())
        self.caseNodeIDs.append(workSeg_int.GetID())
        self.caseNodeIDs.append(labelA.GetID())
        self.caseNodeIDs.append(labelB.GetID())
        self.caseNodeIDs.append(labelNode.GetID())
        self.caseNodeIDs.append(mergedSeg.GetID())

        
        
        displayNode = segNode_artery_PCAT.GetDisplayNode()
              
        if displayNode:
            displayNode.SetVisibility(False)   
        
        
        
        # The created PCAT_seg is a cylinder, so we will make it the shape it would be if we processed it with a threshold.
        self.PCAT_seg_filtered  = self.logic.cloneSegmentation(PCAT_seg, "PCAT_filterd",self.ctNode)        
        
        segmentEditorNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLSegmentEditorNode")
        segmentEditorNode.SetAndObserveSegmentationNode(self.PCAT_seg_filtered )
        #segmentEditorNode.SetAndObserveMasterVolumeNode(self.ctNode)
        if hasattr(segmentEditorNode, "SetAndObserveSourceVolumeNode"):
            segmentEditorNode.SetAndObserveSourceVolumeNode(self.ctNode)
        else:
            segmentEditorNode.SetAndObserveMasterVolumeNode(self.ctNode)
        
        
        segmentation = self.PCAT_seg_filtered .GetSegmentation()
        self.fat_segmentId = segmentation.GetNthSegmentID(0)
        
        segmentEditorNode.SetMaskMode(1)   # InsideSingleSegment
        segmentEditorNode.SetMaskSegmentID(self.fat_segmentId)
        segmentEditorNode.SetOverwriteMode(2)  # OverwriteAllSegments
        
        segmentEditorWidget = slicer.qMRMLSegmentEditorWidget()
        segmentEditorWidget.setMRMLScene(slicer.mrmlScene)
        segmentEditorWidget.setMRMLSegmentEditorNode(segmentEditorNode)
        
        segmentEditorNode.SetSelectedSegmentID(self.fat_segmentId)
        
        segmentEditorWidget.setActiveEffectByName("Threshold")
        effect = segmentEditorWidget.activeEffect()
        
        effect.setParameter("MinimumThreshold", "-190")
        effect.setParameter("MaximumThreshold", "-30")
        
        effect.self().onApply()
        
        # for cleanup
        segmentEditorWidget = None
        self.caseNodeIDs.append(segmentEditorNode.GetID())
        self.caseNodeIDs_2.append(self.PCAT_seg_filtered.GetID())
        
        segmentationdisp = PCAT_seg.GetSegmentation()
        segmentIDdisp = segmentationdisp.GetNthSegmentID(0)  # or segmentation.GetSegmentIdBySegmentName("PCAT")
        segmentdisp = segmentationdisp.GetSegment(segmentIDdisp)
        segmentdisp.SetColor(1.0, 1.0, 0.0)   
        segmentationdisp = self.PCAT_seg_filtered.GetSegmentation()
        segmentIDdisp = segmentationdisp.GetNthSegmentID(0)  # or segmentation.GetSegmentIdBySegmentName("PCAT")
        segmentdisp = segmentationdisp.GetSegment(segmentIDdisp)
        segmentdisp.SetColor(0.0, 1.0, 1.0)   
        

        segmentationdisp2 = PCAT_artery_seg.GetSegmentation()
        segmentIDdisp2 = segmentationdisp2.GetNthSegmentID(0)
        # or segmentation.GetSegmentIdBySegmentName("PCAT")
        segmentdisp2 = segmentationdisp2.GetSegment(segmentIDdisp2)
        segmentdisp2.SetColor(0.0, 0.0, 1.0)
        
        print("step12:cal PCAT value")
        ct_values, PCAT_value_list, PCAT_value = getCTvaluesFromSegmentation(
            PCAT_seg, self.ctNode, self.ct_file_name,
            self.coronary_artery_name, self.save_dir_output, ijk_int,
            export_csv=False,
        )
        
        print("--PCAT HU:", PCAT_value)
        self.pcatValueLabel.setText("N/A" if PCAT_value is None else f"{PCAT_value:.3f}")
        pcatLabelNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode","PCAT_labelmap")
        # export
        slicer.modules.segmentations.logic().ExportAllSegmentsToLabelmapNode(
            PCAT_seg,
            pcatLabelNode
        )
       
        # Contents check
        imageData = pcatLabelNode.GetImageData()
        if imageData is None or imageData.GetPointData().GetScalars() is None:
            raise RuntimeError("PCAT labelmap is empty")
       
       
        # ---- save ----
        ok = slicer.util.saveNode(pcatLabelNode, os.path.join(self.save_dir,f"07_pcat_{self.coronary_artery_name}.nii.gz"))
        
        
        pcatarteryLabelNode = slicer.mrmlScene.AddNewNodeByClass(
            "vtkMRMLLabelMapVolumeNode",
            "PCAT_artery_labelmap"
        )
        # export
        slicer.modules.segmentations.logic().ExportAllSegmentsToLabelmapNode(
            PCAT_artery_seg,
            pcatarteryLabelNode
        )
       
        #  Contents check
        imageData2 = pcatarteryLabelNode.GetImageData()
        if imageData2 is None or imageData2.GetPointData().GetScalars() is None:
            raise RuntimeError("PCAT artry labelmap is empty")
       
       
        #save ----
        ok = slicer.util.saveNode(pcatarteryLabelNode, os.path.join(self.save_dir,
                                                                    f"06_artery_analysis_range_{self.coronary_artery_name}.nii.gz"))
        
        # Save thresholded fat mask on the CT grid for research comparison.
        fatLabel = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
        ids = vtk.vtkStringArray(); ids.InsertNextValue(self.fat_segmentId)
        slicer.modules.segmentations.logic().ExportSegmentsToLabelmapNode(self.PCAT_seg_filtered, ids, fatLabel, self.ctNode)
        fat = slicer.util.arrayFromVolume(fatLabel) != 0
        fat_count = int(np.count_nonzero(fat))
        fat_volume = float(fat_count * np.prod(self.ctNode.GetSpacing()))
        fat_hu = float(np.mean(slicer.util.arrayFromVolume(self.ctNode)[fat], dtype=np.float64)) if fat_count else None
        if not slicer.util.saveNode(fatLabel, os.path.join(self.save_dir, f"08_fat_{self.coronary_artery_name}.nii.gz")):
            raise RuntimeError("Fat mask save failed")
        self.caseNodeIDs.append(fatLabel.GetID())
        # for cleanup
        self.caseNodeIDs.append(pcatLabelNode.GetID())
        self.caseNodeIDs.append(pcatarteryLabelNode.GetID())
        self.clearCaseNodes(caseNodeIDs=self.caseNodeIDs)
       
        
        
        if self.saveOverlayCheckBox.checked:
            overlay_dir = os.path.join(self.save_dir, "overlay")
            os.makedirs(overlay_dir, exist_ok=True)
            
            print("now save overlay")
            labelNode = exportSegToLabel(PCAT_seg, self.ctNode)
            
            saveOverlayImage(
                self.ctNode,
                labelNode,
                outputDir=overlay_dir
            )
        

        csv_params.update(
            PCAT_Volume_mm3=fat_volume,
            PCAT_VoxelCount=fat_count,
            ROI_Volume_mm3=float(ct_values.size * np.prod(self.ctNode.GetSpacing())),
            SelectedLength_mm=float(cumulative_distance_mask[-1]-cumulative_distance_mask[0]),
            MeasurementStatus="OK" if PCAT_value is not None and np.isfinite(PCAT_value) else "EMPTY_FAT_MASK",
            ErrorMessage="" if PCAT_value is not None and np.isfinite(PCAT_value) else "No valid PCAT attenuation",
        )
        return {"pcat_hu": None if PCAT_value is None else float(PCAT_value), "fat_mask_mean_hu": fat_hu, "fat_voxels": fat_count, "fat_volume_mm3": fat_volume, "selected_length_mm": float(cumulative_distance_mask[-1]-cumulative_distance_mask[0])}

class PcatMeasureLogic(ScriptedLoadableModuleLogic):
    def __init__(self):
        pass
        
    def hu_to_color(self, hu):
        
        #HU is normalized to 0 to 1 in the range of -190 to -30,
        #and linearly interpolated between #00f5d4 (low) and #fee440 (high) using that value.
        

        # Normalize HU to 0 to 1
        hu_min = -190.0
        hu_max = -30.0
        t = (hu - hu_min) / (hu_max - hu_min)
        t = np.clip(t, 0.0, 1.0)

        # color（RGB 0〜255）
        c_low = np.array([0x4c, 0xd9, 0x64], dtype=float) # #4cd964（green）
        c_high = np.array([0xf3, 0x42, 0x13], dtype=float) # #f34213（orangered）

        #  linear interpolation
        rgb = (1 - t) * c_low + t * c_high
        return rgb.astype(np.uint8)
    
        
    def createColorizedOriginal(self, volumeNode, segmentationNode, pcatSegID):
        
        # get Original CT 
        
        ct = slicer.util.arrayFromVolume(volumeNode)

        # Window / Level （Window=800, Level=250）
        window = 800.0
        level = 250.0

        minHU = level - window / 2.0  # -150
        maxHU = level + window / 2.0  # 650

        ct_wl = (ct - minHU) / (maxHU - minHU)
        ct_norm = np.clip(ct_wl * 255.0, 0, 255).astype(np.uint8)

        #get  PCAT mask
        labelmapNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLLabelMapVolumeNode")
    
        ids = vtk.vtkStringArray()
        ids.InsertNextValue(pcatSegID)

        slicer.modules.segmentations.logic().ExportSegmentsToLabelmapNode(
            segmentationNode, ids, labelmapNode, volumeNode
        )
        if labelmapNode.GetImageData() is None:
                    raise RuntimeError("Labelmap export failed: no image data created") 
        mask = slicer.util.arrayFromVolume(labelmapNode).astype(bool)

        # get HU 
        hu = slicer.util.arrayFromVolume(volumeNode)

        # createRGBAimages
        h, w, d = ct.shape
        rgba = np.zeros((h, w, d, 4), dtype=np.uint8)

        #  CT2RGB
        rgba[..., 0] = ct_norm
        rgba[..., 1] = ct_norm
        rgba[..., 2] = ct_norm
        rgba[..., 3] = 255

        # hu_to_color() only pcat area
        hu_vals = hu[mask]
        colors = np.array([self.hu_to_color(v) for v in hu_vals])

        rgba[mask, 0] = colors[:, 0]  # R
        rgba[mask, 1] = colors[:, 1]  # G
        rgba[mask, 2] = colors[:, 2]  # B

        #VectorVolume save
        outNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLVectorVolumeNode")
        slicer.util.updateVolumeFromArray(outNode, rgba)
        outNode.CopyOrientation(volumeNode)

        displayNode = slicer.mrmlScene.AddNewNodeByClass("vtkMRMLVectorVolumeDisplayNode")
        slicer.mrmlScene.AddNode(displayNode)
        outNode.SetAndObserveDisplayNodeID(displayNode.GetID())

        displayNode.SetDefaultColorMap()
        slicer.mrmlScene.RemoveNode(labelmapNode)

        return outNode   
    
    def closest_point(self,points, ref):
        ref = np.array(ref)
        return min(points, key=lambda p: np.linalg.norm(np.array(p) - ref))  
    
    def sanitize_filename(self,name):
        return re.sub(r'[\\/:*?"<>|]', '_', name)
    
    def rasToIjkPoints(self,volumeNode, rasPoints):
        
        #rasPoints: (N,3) numpy array in RAS
        #return: (N,3) numpy array in IJK (float)
        
        rasToIjk = vtk.vtkMatrix4x4()
        volumeNode.GetRASToIJKMatrix(rasToIjk)
    
        ijkPoints = np.zeros_like(rasPoints, dtype=float)
    
        for i, p in enumerate(rasPoints):
            ijk_h = rasToIjk.MultiplyPoint([p[0], p[1], p[2], 1.0])
            ijkPoints[i] = ijk_h[:3]

        return ijkPoints
    
    #%% PCAT and artery segmentation calulation method
    def setupSegmentEditor(self,mergedSeg, ctNode):
        segmentEditorNode = slicer.mrmlScene.AddNewNodeByClass(
            "vtkMRMLSegmentEditorNode"
        )
        segmentEditorNode.SetAndObserveSegmentationNode(mergedSeg)
        #segmentEditorNode.SetAndObserveMasterVolumeNode(ctNode)
        if hasattr(segmentEditorNode, "SetAndObserveSourceVolumeNode"):
            segmentEditorNode.SetAndObserveSourceVolumeNode(ctNode)
        else:
            segmentEditorNode.SetAndObserveMasterVolumeNode(ctNode)
        
    
    
        segmentEditorWidget = slicer.qMRMLSegmentEditorWidget()
        segmentEditorWidget.setMRMLScene(slicer.mrmlScene)
        segmentEditorWidget.setMRMLSegmentEditorNode(segmentEditorNode)
    
        return segmentEditorNode, segmentEditorWidget
    
    def cloneSegmentation(self,sourceSeg, newName,referenceVolume):
        newSeg = slicer.mrmlScene.AddNewNodeByClass(
            "vtkMRMLSegmentationNode", newName
        )
        newSeg.CreateDefaultDisplayNodes()
        newSeg.SetReferenceImageGeometryParameterFromVolumeNode(referenceVolume)
        newSeg.GetSegmentation().DeepCopy(sourceSeg.GetSegmentation())
        return newSeg
    
    def subtractSegment(self,mergedSeg, ctNode, segmentIdB, segmentIdA):
        segmentEditorNode, segmentEditorWidget = self.setupSegmentEditor(
            mergedSeg, ctNode
        )
    
        segmentEditorNode.SetSelectedSegmentID(segmentIdB)
        segmentEditorNode.SetActiveEffectName("Logical operators")
    
        effect = segmentEditorWidget.activeEffect()
        if effect is None:
            raise RuntimeError("Logical operators effect not available.")
    
        effect.setParameter("Operation", "SUBTRACT")
        effect.setParameter("ModifierSegmentID", segmentIdA)
    
        effect.self().onApply()
        slicer.app.processEvents()
    
        # cleanup
        segmentEditorWidget = None
        slicer.mrmlScene.RemoveNode(segmentEditorNode)
       
    def intersectSegment(self,mergedSeg, ctNode, segmentIdB, segmentIdA):
        segmentEditorNode, segmentEditorWidget = self.setupSegmentEditor(
            mergedSeg, ctNode
        )
    
        segmentEditorNode.SetSelectedSegmentID(segmentIdB)
        segmentEditorNode.SetActiveEffectName("Logical operators")
    
        effect = segmentEditorWidget.activeEffect()
        if effect is None:
            raise RuntimeError("Logical operators effect not available.")
    
        effect.setParameter("Operation", "INTERSECT")
        effect.setParameter("ModifierSegmentID", segmentIdA)
    
        effect.self().onApply()
        slicer.app.processEvents()
    
        # cleanup
        segmentEditorWidget = None
        slicer.mrmlScene.RemoveNode(segmentEditorNode)
        
    def find_first_bifurcation(self, mergedCenterlines, coord_mm, tol):
        
        #Returns a list of branch IDs that belong to the first branch
        
        start_points = []
        for i in range(mergedCenterlines.GetNumberOfCells()):
            start_points.append(coord_mm[i][0])
    
        start_points = np.array(start_points)
    
        # start point
        groups = []
        used = set()
    
        for i in range(len(start_points)):
            if i in used:
                continue
            group = [i]
            for j in range(i+1, len(start_points)):
                if np.linalg.norm(start_points[i] - start_points[j]) < tol:
                    group.append(j)
            if len(group) >= 2:
                # first bifurcation
                return group  
            used.update(group)
    
        return []
    
    def classify_LAD_LCX(self, branch_ids,coord_mm):
           
        #Determine LAD/LCX from branch ID immediately after LM bifurcation 
        
        scores = {}
         
        for bid in branch_ids:
            pts = coord_mm[bid]
            n = min(15, len(pts)-1)
         
            v = pts[n] - pts[0]
            v = v / np.linalg.norm(v)
         
            vx, vy, vz = v
         
            # LAD: Assuming that the downward direction (Z-) is strong
            lad_score = -vz
         
            # LCX: Assuming  Z is small, along the XY plane + back wall direction
            lcx_score = (1 - abs(vz)) + abs(vy)
         
            scores[bid] = (lad_score, lcx_score)
         
        lad_id = max(scores, key=lambda k: scores[k][0])
         
        # Selecting LCX from other than LAD
        lcx_candidates = {k: v for k, v in scores.items() if k != lad_id}
        lcx_id = max(lcx_candidates, key=lambda k: lcx_candidates[k][1])
         
        return lad_id, lcx_id
    
    def collect_until_length(self, start_id,coord_mm, mergedCenterlines,target_len=40.0, angle_th=np.deg2rad(30)):
        
        #In the case of LAD and LCX, search for bifurcation and assign numbers automatically to some extent
        
        collected = [start_id]
        cum_len = 0.0
    
        pts_prev = coord_mm[start_id]
        v_prev = pts_prev[-1] - pts_prev[0]
        v_prev /= np.linalg.norm(v_prev)
    
        diffs = np.diff(pts_prev, axis=0)
        cum_len += np.sum(np.linalg.norm(diffs, axis=1))
    
        for i in range(start_id+1, mergedCenterlines.GetNumberOfCells()):
            pts = coord_mm[i]
            v = pts[min(10, len(pts)-1)] - pts[0]
            v /= np.linalg.norm(v)
    
            # Continue only those with similar directions
            if np.arccos(np.clip(np.dot(v_prev, v), -1, 1)) < angle_th:
                collected.append(i)
                diffs = np.diff(pts, axis=0)
                cum_len += np.sum(np.linalg.norm(diffs, axis=1))
                v_prev = v
    
            if cum_len >= target_len:
                break
    
        return collected
 